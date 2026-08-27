from __future__ import annotations

import json
import re
import socket
from typing import Any, Iterable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from src.config import get_config
from src.i18n import t
from src.models import LOWEST_DOWN_PAYMENT_PREFERENCE, Requirements
from src.utils import get_logger, normalize_text


logger = get_logger(__name__)


class LLMError(RuntimeError):
    """Base error with a message safe to render in Streamlit."""

    public_message = t("error.ai_unavailable")

    def __init__(self, message: str, public_message: str | None = None):
        super().__init__(message)
        if public_message is not None:
            self.public_message = public_message


class LLMConfigurationError(LLMError):
    public_message = t("error.ai_config")


class LLMUnavailableError(LLMError):
    public_message = t("error.ai_unavailable")


class LLMModelUnavailableError(LLMError):
    pass


class LLMTimeoutError(LLMError):
    public_message = t("error.ai_timeout")


class LLMProviderError(LLMError):
    pass


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
AMOUNT_PATTERN = r"(\d+(?:[.,]\d+)?)\s*(m|mn|million|millions|مليون|ملايين|k|thousand|thousands|الف|ألف)?"


def parse_amount(number: str, suffix: str | None = None) -> float:
    value = float(number.replace(",", ""))
    multiplier = {
        "m": 1_000_000,
        "mn": 1_000_000,
        "million": 1_000_000,
        "millions": 1_000_000,
        "مليون": 1_000_000,
        "ملايين": 1_000_000,
        "k": 1_000,
        "thousand": 1_000,
        "thousands": 1_000,
        "الف": 1_000,
        "ألف": 1_000,
    }.get((suffix or "").lower(), 1)
    return value * multiplier


def _context_amount(text: str, keywords: str) -> float | None:
    # Keep the amount tied to its explicit customer-supplied field while
    # accepting common Egyptian-Arabic ways of expressing an upper limit.
    connector = (
        r"of|is|:|=|حوالي|حدود|"
        r"ما\s*يزدش\s*عن|ما\s*يزيدش\s*عن|"
        r"لا\s*يزيد\s*عن|بحد\s*(?:اقصى|أقصى)"
    )
    pattern = rf"(?:{keywords})\s*(?:(?:{connector})\s*)?{AMOUNT_PATTERN}"
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return None
    return parse_amount(match.group(1), match.group(2))


def _possessive_budget_amount(text: str) -> float | None:
    """Treat 'I have X' as budget evidence unless X is explicitly a deposit."""
    match = re.search(
        rf"(?:عندي|معايا|معي)\s*(?:حوالي)?\s*{AMOUNT_PATTERN}",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    following = normalize_text(text[match.end() : match.end() + 24])
    if any(term in following for term in ("مقدم", "دفعه اولى", "عربون", "deposit")):
        return None
    return parse_amount(match.group(1), match.group(2))


def heuristic_extract(text: str, known_locations: Iterable[str] = ()) -> Requirements:
    original = text.translate(ARABIC_DIGITS)
    # NFKD can leave Arabic hamza as a combining mark; remove it here so
    # evidence phrases such as "أقل مقدم" match their normalized aliases.
    normalized = normalize_text(original).replace("\u0654", "").replace("\u0655", "")

    property_type = None
    type_aliases = {
        "Apartment": ("apartment", "flat", "شقه", "شقة", "شقق"),
        "Studio": ("studio", "استوديو"),
        "Villa": ("villa", "فيلا"),
        "Townhouse": ("townhouse", "town house", "تاون هاوس"),
        "Duplex": ("duplex", "دوبلكس"),
        "Chalet": ("chalet", "شاليه"),
        "Penthouse": ("penthouse", "بنتهاوس", "بنت هاوس"),
        "Shop": ("shop", "retail", "محل", "محلات"),
        "Office": ("office", "administrative", "مكتب", "مكاتب", "اداري", "إداري"),
        "Clinic": ("clinic", "عياده", "عيادة", "عيادات"),
        "Commercial": ("commercial", "تجاري", "تجارية"),
    }
    for canonical, aliases in type_aliases.items():
        if any(normalize_text(alias) in normalized for alias in aliases):
            property_type = canonical
            break

    bedrooms = None
    bedroom_match = re.search(
        r"(\d+)\s*(?:[- ]?bed(?:room)?s?|غرف(?:ه|ة)?|غرف)", original, flags=re.IGNORECASE
    )
    if bedroom_match:
        bedrooms = int(bedroom_match.group(1))

    budget = _context_amount(
        original,
        r"budget|max(?:imum)? budget|under|below|up to|less than|في حدود|حدود|ميزاني(?:ه|ة)|تحت|بحد اقصى|بحد أقصى|حد اقصى|حد أقصى|اقل من|أقل من",
    )
    if budget is None:
        budget = _possessive_budget_amount(original)
    down_payment = _context_amount(
        original, r"down payment|deposit|max(?:imum)? deposit|مقدم|دفعة اولى|دفعة أولى"
    )
    installment = _context_amount(
        original, r"installment|monthly payment|قسط|قسط شهري"
    )

    area_min = None
    area_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:m2|m²|sqm|square meters?|متر)", original, re.I)
    if area_match:
        area_min = float(area_match.group(1))

    location = None
    for candidate in sorted(known_locations, key=len, reverse=True):
        if normalize_text(candidate) in normalized:
            location = candidate
            break

    if not location:
        location_aliases = {
            "new damietta": ("دمياط الجديدة", "دمياط الجديده"),
            "new cairo": ("القاهرة الجديدة", "القاهره الجديده", "التجمع"),
            "sheikh zayed": ("الشيخ زايد",),
            "6th of october": ("السادس من اكتوبر", "6 اكتوبر"),
        }
        known_by_normalized = {
            normalize_text(candidate): candidate for candidate in known_locations
        }
        for canonical, aliases in location_aliases.items():
            if any(normalize_text(alias) in normalized for alias in aliases):
                location = known_by_normalized.get(canonical)
                if location:
                    break

    if not location:
        location_patterns = [
            r"(?:in|at|around|في)\s+([A-Za-z\u0600-\u06ff ]+?)(?:,| under| below| with| budget| و|$)",
        ]
        for pattern in location_patterns:
            match = re.search(pattern, original, re.I)
            if match:
                candidate = match.group(1).strip()
                normalized_candidate = normalize_text(candidate)
                blocked_location_terms = (
                    "حدود",
                    "ميزانيه",
                    "مليون",
                    "مقدم",
                    "قسط",
                    "شقه",
                    "شقق",
                    "وحده",
                    "وحدات",
                    "محل",
                    "محلات",
                    "مكتب",
                    "متاح",
                    "جاهز",
                    "استلام",
                )
                if (
                    1 <= len(candidate.split()) <= 4
                    and not any(term in normalized_candidate for term in blocked_location_terms)
                ):
                    location = candidate
                    break

    purpose = None
    if any(token in normalized for token in ("investment", "invest", "استثمار")):
        purpose = "Investment"
    elif any(token in normalized for token in ("residential", "home", "living", "سكن", "سكني")):
        purpose = "Residential"

    finishing = None
    if any(token in normalized for token in ("fully finished", "تشطيب كامل", "متشطب")):
        finishing = "Fully Finished"
    elif any(token in normalized for token in ("semi finished", "نصف تشطيب")):
        finishing = "Semi Finished"
    elif any(token in normalized for token in ("core shell", "بدون تشطيب")):
        finishing = "Core & Shell"

    delivery = None
    if any(token in normalized for token in ("ready to move", "ready now", "immediate", "جاهز", "استلام فوري")):
        delivery = "Ready to Move"
    else:
        delivery_match = re.search(
            r"(?:delivery|handover|استلام|تسليم)(?:\s+(?:in|في|سنة))?\s*(20\d{2})",
            original,
            re.IGNORECASE,
        )
        if delivery_match:
            delivery = delivery_match.group(1)

    other_preferences: tuple[str, ...] = ()
    if any(
        phrase in normalized
        for phrase in (
            "lowest down payment",
            "lowest possible down payment",
            "minimum down payment",
            "اقل مقدم",
        )
    ):
        other_preferences = (LOWEST_DOWN_PAYMENT_PREFERENCE,)

    return Requirements(
        property_type=property_type,
        location=location,
        budget_max=budget,
        down_payment_max=down_payment,
        installment_max=installment,
        bedrooms=bedrooms,
        area_min=area_min,
        purpose=purpose,
        finishing=finishing,
        delivery_preference=delivery,
        other_preferences=other_preferences,
    )


REQUIREMENTS_SCHEMA = {
    "type": "object",
    "properties": {
        "property_type": {"type": ["string", "null"]},
        "location": {"type": ["string", "null"]},
        "budget_max": {"type": ["number", "null"]},
        "down_payment_max": {"type": ["number", "null"]},
        "installment_max": {"type": ["number", "null"]},
        "bedrooms": {"type": ["integer", "null"]},
        "area_min": {"type": ["number", "null"]},
        "purpose": {"type": ["string", "null"]},
        "finishing": {"type": ["string", "null"]},
        "delivery_preference": {"type": ["string", "null"]},
        "other_preferences": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "property_type",
        "location",
        "budget_max",
        "down_payment_max",
        "installment_max",
        "bedrooms",
        "area_min",
        "purpose",
        "finishing",
        "delivery_preference",
        "other_preferences",
    ],
    "additionalProperties": False,
}


def _extraction_instructions(known_locations: Iterable[str]) -> str:
    return (
        "Extract only explicitly stated real-estate requirements. Understand Egyptian Arabic, "
        "Modern Standard Arabic, English, and mixed language. Convert million/k amounts into full "
        "numbers. Keep canonical schema values in English and do not translate inventory location "
        "names. Use null when unknown; never infer unstated preferences. Financial values require "
        "an explicit numeric amount in the visitor message: never invent a budget, down payment, or "
        "installment and never copy a recommended property's values. A qualitative request for the "
        "lowest possible down payment belongs in other_preferences while down_payment_max remains "
        "null. Known inventory locations: "
        + ", ".join(sorted(set(known_locations)))
    )


def verify_extracted_requirements(
    text: str,
    extracted: Requirements,
    known_locations: Iterable[str] = (),
) -> Requirements:
    """Keep only requirement values supported by the customer's current text.

    The model is useful for language understanding, but it is not an evidence
    source. Numeric requirements in particular are accepted only when the
    deterministic parser finds the corresponding number in the customer's
    message. The same evidence boundary is applied to the other structured
    fields so lead data cannot contain a model guess.
    """
    evidence = heuristic_extract(text, known_locations)
    grounded_preferences = list(evidence.other_preferences)
    normalized_text = normalize_text(text)
    for preference in extracted.other_preferences:
        cleaned = " ".join(str(preference).split())
        if cleaned and normalize_text(cleaned) in normalized_text:
            grounded_preferences.append(cleaned)

    return Requirements(
        property_type=evidence.property_type,
        location=evidence.location,
        budget_max=evidence.budget_max,
        down_payment_max=evidence.down_payment_max,
        installment_max=evidence.installment_max,
        bedrooms=evidence.bedrooms,
        area_min=evidence.area_min,
        purpose=evidence.purpose,
        finishing=evidence.finishing,
        delivery_preference=evidence.delivery_preference,
        other_preferences=tuple(dict.fromkeys(grounded_preferences)),
    )


def _read_json(request: Request, timeout: float) -> dict[str, Any]:
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except (TimeoutError, socket.timeout) as exc:
        raise LLMTimeoutError("The local LLM request timed out.") from exc
    except HTTPError as exc:
        raise LLMUnavailableError(f"The local LLM service returned HTTP {exc.code}.") from exc
    except URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise LLMTimeoutError("The local LLM request timed out.") from exc
        raise LLMUnavailableError("The configured local LLM service is unreachable.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LLMProviderError("The local LLM service returned an invalid response.") from exc


def _ollama_generate(prompt: str, instructions: str, schema: dict[str, Any] | None) -> str:
    config = get_config()
    if not config.ollama_base_url:
        raise LLMConfigurationError("OLLAMA_BASE_URL is required when LLM_PROVIDER=ollama.")

    tags_request = Request(f"{config.ollama_base_url}/api/tags", method="GET")
    tags = _read_json(tags_request, config.ollama_health_timeout_seconds)
    available_models = {
        str(value)
        for model in tags.get("models", [])
        for value in (model.get("name"), model.get("model"))
        if value
    }
    if config.ollama_model not in available_models:
        raise LLMModelUnavailableError(
            f"Configured Ollama model '{config.ollama_model}' is not installed.",
            public_message=t("error.ai_unavailable"),
        )

    body: dict[str, Any] = {
        "model": config.ollama_model,
        "prompt": f"{instructions}\n\nVisitor message:\n{prompt}",
        "stream": False,
        "options": {"temperature": 0},
    }
    if schema is not None:
        body["format"] = schema
    generate_request = Request(
        f"{config.ollama_base_url}/api/generate",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    result = _read_json(generate_request, config.ollama_timeout_seconds)
    answer = result.get("response")
    if not isinstance(answer, str) or not answer.strip():
        raise LLMProviderError("The local LLM service returned an empty response.")
    return answer


def _is_provider_timeout(exc: Exception) -> bool:
    return isinstance(exc, (TimeoutError, socket.timeout)) or type(exc).__name__ in {
        "APITimeoutError",
        "ConnectTimeout",
        "ReadTimeout",
        "TimeoutException",
    }


def _openai_compatible_generate(
    prompt: str,
    instructions: str,
    schema: dict[str, Any] | None,
    *,
    provider_name: str,
    api_key: str,
    api_key_variable: str,
    model: str,
    model_variable: str,
    timeout_seconds: float,
    client: Any | None,
    base_url: str | None = None,
    default_headers: dict[str, str] | None = None,
) -> str:
    provider_value = provider_name.lower()
    if not api_key:
        raise LLMConfigurationError(
            f"{api_key_variable} is required when LLM_PROVIDER={provider_value}."
        )
    if not model:
        raise LLMConfigurationError(
            f"{model_variable} is required when LLM_PROVIDER={provider_value}."
        )
    if client is None:
        from openai import OpenAI

        client_options: dict[str, Any] = {
            "api_key": api_key,
            "timeout": timeout_seconds,
        }
        if base_url:
            client_options["base_url"] = base_url
        if default_headers:
            client_options["default_headers"] = default_headers
        client = OpenAI(**client_options)
    text_config = None
    if schema is not None:
        text_config = {
            "format": {
                "type": "json_schema",
                "name": "property_requirements",
                "strict": True,
                "schema": schema,
            }
        }
    try:
        request: dict[str, Any] = {
            "model": model,
            "instructions": instructions,
            "input": prompt,
            "timeout": timeout_seconds,
        }
        if text_config is not None:
            request["text"] = text_config
        response = client.responses.create(**request)
    except Exception as exc:
        if _is_provider_timeout(exc):
            raise LLMTimeoutError(f"The {provider_name} request timed out.") from exc
        raise LLMProviderError(f"The {provider_name} API request failed.") from exc
    answer = getattr(response, "output_text", None)
    if not isinstance(answer, str) or not answer.strip():
        raise LLMProviderError(f"The {provider_name} API returned an empty response.")
    return answer


def _openrouter_generate(
    prompt: str,
    instructions: str,
    schema: dict[str, Any] | None,
    client: Any | None = None,
) -> str:
    config = get_config()
    headers: dict[str, str] = {}
    if config.openrouter_site_url:
        headers["HTTP-Referer"] = config.openrouter_site_url
    if config.openrouter_app_name:
        headers["X-OpenRouter-Title"] = config.openrouter_app_name
    return _openai_compatible_generate(
        prompt,
        instructions,
        schema,
        provider_name="OpenRouter",
        api_key=config.openrouter_api_key,
        api_key_variable="OPENROUTER_API_KEY",
        model=config.openrouter_model,
        model_variable="OPENROUTER_MODEL",
        timeout_seconds=config.llm_timeout_seconds,
        client=client,
        base_url=OPENROUTER_BASE_URL,
        default_headers=headers,
    )


def _openai_generate(
    prompt: str,
    instructions: str,
    schema: dict[str, Any] | None,
    client: Any | None = None,
) -> str:
    config = get_config()
    return _openai_compatible_generate(
        prompt,
        instructions,
        schema,
        provider_name="OpenAI",
        api_key=config.openai_api_key,
        api_key_variable="OPENAI_API_KEY",
        model=config.openai_model,
        model_variable="OPENAI_MODEL",
        timeout_seconds=config.llm_timeout_seconds,
        client=client,
    )


def generate_answer(
    prompt: str,
    *,
    instructions: str = "",
    schema: dict[str, Any] | None = None,
    openai_client: Any | None = None,
    openrouter_client: Any | None = None,
) -> str:
    """Provider-neutral text generation entry point used by the application."""
    provider = get_config().llm_provider
    if provider == "ollama":
        return _ollama_generate(prompt, instructions, schema)
    if provider == "openrouter":
        return _openrouter_generate(
            prompt, instructions, schema, client=openrouter_client
        )
    if provider == "openai":
        return _openai_generate(prompt, instructions, schema, client=openai_client)
    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{provider}'. Expected 'openrouter', 'openai', or 'ollama'."
    )


def extract_requirements(
    text: str,
    known_locations: Iterable[str] = (),
    existing: Requirements | None = None,
) -> Requirements:
    known_locations = tuple(known_locations)
    try:
        answer = generate_answer(
            text,
            instructions=_extraction_instructions(known_locations),
            schema=REQUIREMENTS_SCHEMA,
        )
        payload = json.loads(answer)
        payload["other_preferences"] = tuple(payload.get("other_preferences") or ())
        extracted = Requirements(**payload)
    except (json.JSONDecodeError, TypeError, ValueError):
        logger.warning(
            "Requirement extraction returned malformed structured data; using grounded deterministic extraction.",
            exc_info=True,
        )
        verified = heuristic_extract(text, known_locations)
        return existing.merge(verified) if existing else verified
    except LLMError:
        logger.warning(
            "Requirement extraction provider failed; using grounded deterministic extraction.",
            exc_info=True,
        )
        verified = heuristic_extract(text, known_locations)
        return existing.merge(verified) if existing else verified
    verified = verify_extracted_requirements(text, extracted, known_locations)
    return existing.merge(verified) if existing else verified


def next_follow_up(requirements: Requirements) -> str | None:
    if not requirements.property_type:
        return "What type of property would you prefer—an apartment, villa, townhouse, or chalet?"
    if not requirements.budget_max:
        return "What is the highest total price you would be comfortable with?"
    if not requirements.location:
        return "Which area or city would you prefer?"
    return None
