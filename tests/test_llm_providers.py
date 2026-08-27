from __future__ import annotations

import json
from types import SimpleNamespace
from urllib.error import URLError

import openai
import pytest

import src.config as config_module
import src.llm as llm


def fake_config(provider: str = "ollama", **overrides):
    values = {
        "llm_provider": provider,
        "llm_timeout_seconds": 6,
        "openrouter_api_key": "openrouter-test-key",
        "openrouter_model": "openrouter/free",
        "openrouter_site_url": "https://aqarflow.example",
        "openrouter_app_name": "AqarFlow",
        "ollama_base_url": "http://localhost:11434",
        "ollama_model": "granite3.3:latest",
        "ollama_health_timeout_seconds": 3,
        "ollama_timeout_seconds": 60,
        "openai_api_key": "test-key",
        "openai_model": "gpt-5.6-luna",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class FakeHttpResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class FakeOpenAIClient:
    def __init__(self, output_text: str = '{"property_type":"Apartment"}', error=None):
        self.output_text = output_text
        self.error = error
        self.request = None
        self.responses = self

    def create(self, **kwargs):
        self.request = kwargs
        if self.error:
            raise self.error
        return SimpleNamespace(output_text=self.output_text)


def test_default_provider_is_ollama(monkeypatch) -> None:
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    config_module.get_config.cache_clear()
    try:
        assert config_module.get_config().llm_provider == "ollama"
    finally:
        config_module.get_config.cache_clear()


@pytest.mark.parametrize("provider", ["openrouter", "openai", "ollama"])
def test_provider_configuration_selection(monkeypatch, provider) -> None:
    monkeypatch.setenv("LLM_PROVIDER", provider)
    config_module.get_config.cache_clear()
    try:
        assert config_module.get_config().llm_provider == provider
    finally:
        config_module.get_config.cache_clear()


def test_ollama_success_checks_health_and_uses_configured_model(monkeypatch) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config())
    calls = []

    def fake_urlopen(request, timeout):
        calls.append((request, timeout))
        if request.full_url.endswith("/api/tags"):
            return FakeHttpResponse({"models": [{"name": "granite3.3:latest"}]})
        payload = json.loads(request.data.decode("utf-8"))
        assert payload["model"] == "granite3.3:latest"
        assert payload["stream"] is False
        assert payload["format"] == llm.REQUIREMENTS_SCHEMA
        assert "Known inventory locations" in payload["prompt"]
        return FakeHttpResponse({"response": '{"property_type":"Apartment"}'})

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    answer = llm.generate_answer(
        "apartment under 4M",
        instructions="Known inventory locations: New Cairo",
        schema=llm.REQUIREMENTS_SCHEMA,
    )
    assert json.loads(answer)["property_type"] == "Apartment"
    assert calls[0][0].get_method() == "GET"
    assert calls[0][1] == 3
    assert calls[1][0].get_method() == "POST"
    assert calls[1][1] == 60
    assert all(not request.full_url.endswith("/api/pull") for request, _ in calls)


def test_ollama_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config())
    monkeypatch.setattr(
        llm, "urlopen", lambda request, timeout: (_ for _ in ()).throw(URLError("refused"))
    )
    with pytest.raises(llm.LLMUnavailableError) as error:
        llm.generate_answer("hello")
    assert "المساعد مش متاح" in error.value.public_message


def test_ollama_model_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config())
    monkeypatch.setattr(
        llm,
        "urlopen",
        lambda request, timeout: FakeHttpResponse({"models": [{"name": "other:latest"}]}),
    )
    with pytest.raises(llm.LLMModelUnavailableError) as error:
        llm.generate_answer("hello")
    assert "granite3.3:latest" not in error.value.public_message
    assert "المساعد مش متاح" in error.value.public_message
    assert "granite3.3:latest" in str(error.value)


def test_ollama_generation_timeout(monkeypatch) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config())
    call_count = 0

    def fake_urlopen(request, timeout):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return FakeHttpResponse({"models": [{"name": "granite3.3:latest"}]})
        raise TimeoutError("timed out")

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    with pytest.raises(llm.LLMTimeoutError):
        llm.generate_answer("hello")


def test_openai_success_preserves_responses_api(monkeypatch) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config("openai"))
    client = FakeOpenAIClient('{"property_type":"Apartment"}')
    answer = llm.generate_answer(
        "apartment under 4M",
        instructions="Extract requirements",
        schema=llm.REQUIREMENTS_SCHEMA,
        openai_client=client,
    )
    assert json.loads(answer)["property_type"] == "Apartment"
    assert client.request["model"] == "gpt-5.6-luna"
    assert client.request["input"] == "apartment under 4M"
    assert client.request["text"]["format"]["type"] == "json_schema"
    assert client.request["timeout"] == 6


def test_openrouter_uses_compatible_endpoint_headers_and_configured_model(
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        llm,
        "get_config",
        lambda: fake_config("openrouter", openrouter_model="provider/model:free"),
    )
    client = FakeOpenAIClient('{"property_type":"Apartment"}')
    constructor = {}

    def fake_openai(**kwargs):
        constructor.update(kwargs)
        return client

    monkeypatch.setattr(openai, "OpenAI", fake_openai)
    answer = llm.generate_answer(
        "apartment under 4M",
        instructions="Extract requirements",
        schema=llm.REQUIREMENTS_SCHEMA,
    )

    assert json.loads(answer)["property_type"] == "Apartment"
    assert constructor == {
        "api_key": "openrouter-test-key",
        "timeout": 6,
        "base_url": "https://openrouter.ai/api/v1",
        "default_headers": {
            "HTTP-Referer": "https://aqarflow.example",
            "X-OpenRouter-Title": "AqarFlow",
        },
    }
    assert client.request["model"] == "provider/model:free"
    assert client.request["timeout"] == 6
    assert client.request["text"]["format"]["type"] == "json_schema"


def test_openai_direct_client_does_not_use_openrouter_endpoint(monkeypatch) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config("openai"))
    client = FakeOpenAIClient("direct response")
    constructor = {}

    def fake_openai(**kwargs):
        constructor.update(kwargs)
        return client

    monkeypatch.setattr(openai, "OpenAI", fake_openai)
    assert llm.generate_answer("hello") == "direct response"
    assert constructor == {"api_key": "test-key", "timeout": 6}


def test_openai_missing_api_key(monkeypatch) -> None:
    monkeypatch.setattr(
        llm, "get_config", lambda: fake_config("openai", openai_api_key="")
    )
    with pytest.raises(llm.LLMConfigurationError) as error:
        llm.generate_answer("hello", openai_client=FakeOpenAIClient())
    assert "OPENAI_API_KEY" in str(error.value)


def test_openrouter_missing_api_key(monkeypatch) -> None:
    monkeypatch.setattr(
        llm,
        "get_config",
        lambda: fake_config("openrouter", openrouter_api_key=""),
    )
    with pytest.raises(llm.LLMConfigurationError) as error:
        llm.generate_answer("hello", openrouter_client=FakeOpenAIClient())
    assert "OPENROUTER_API_KEY" in str(error.value)


@pytest.mark.parametrize(
    ("provider", "overrides"),
    (
        ("openrouter", {"openrouter_api_key": ""}),
        ("openrouter", {"openrouter_model": ""}),
        ("openai", {"openai_api_key": ""}),
        ("openai", {"openai_model": ""}),
    ),
)
def test_missing_selected_cloud_provider_config_uses_grounded_fallback(
    monkeypatch, provider, overrides
) -> None:
    monkeypatch.setattr(
        llm,
        "get_config",
        lambda: fake_config(provider, **overrides),
    )

    result = llm.extract_requirements("apartment under 3 million")

    assert result.property_type == "Apartment"
    assert result.budget_max == 3_000_000
    assert result.down_payment_max is None


@pytest.mark.parametrize(
    ("provider", "client_argument"),
    (("openrouter", "openrouter_client"), ("openai", "openai_client")),
)
def test_cloud_provider_timeout_is_wrapped_without_waiting(
    monkeypatch, provider, client_argument
) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config(provider))
    client = FakeOpenAIClient(error=TimeoutError("timed out immediately"))

    with pytest.raises(llm.LLMTimeoutError):
        llm.generate_answer("hello", **{client_argument: client})

    assert client.request["timeout"] == 6


@pytest.mark.parametrize(
    ("provider", "adapter"),
    (
        ("openrouter", "_openrouter_generate"),
        ("openai", "_openai_generate"),
        ("ollama", "_ollama_generate"),
    ),
)
def test_public_generation_dispatches_selected_provider(
    monkeypatch, provider, adapter
) -> None:
    calls = []
    monkeypatch.setattr(llm, "get_config", lambda: fake_config(provider))
    for name in ("_openrouter_generate", "_openai_generate", "_ollama_generate"):
        monkeypatch.setattr(
            llm,
            name,
            lambda *args, _name=name, **kwargs: calls.append(_name) or "{}",
        )

    assert llm.generate_answer("hello") == "{}"
    assert calls == [adapter]


@pytest.mark.parametrize("provider", ["openrouter", "openai", "ollama"])
def test_grounding_is_identical_for_every_provider(monkeypatch, provider) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config(provider))
    adapter = {
        "openrouter": "_openrouter_generate",
        "openai": "_openai_generate",
        "ollama": "_ollama_generate",
    }[provider]
    monkeypatch.setattr(
        llm,
        adapter,
        lambda *args, **kwargs: json.dumps(
            {
                "property_type": "Apartment",
                "location": None,
                "budget_max": 3_000_000,
                "down_payment_max": None,
                "installment_max": None,
                "bedrooms": None,
                "area_min": None,
                "purpose": None,
                "finishing": None,
                "delivery_preference": None,
                "other_preferences": [],
            }
        ),
    )

    result = llm.extract_requirements("عايز شقة أقل من 3 مليون")
    assert result.property_type == "Apartment"
    assert result.budget_max == 3_000_000


@pytest.mark.parametrize("provider", ["openrouter", "openai", "ollama"])
def test_no_provider_can_invent_numeric_lowest_down_payment(
    monkeypatch, provider
) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config(provider))
    adapter = {
        "openrouter": "_openrouter_generate",
        "openai": "_openai_generate",
        "ollama": "_ollama_generate",
    }[provider]
    monkeypatch.setattr(
        llm,
        adapter,
        lambda *args, **kwargs: json.dumps(
            {
                "property_type": None,
                "location": None,
                "budget_max": None,
                "down_payment_max": 500_000,
                "installment_max": None,
                "bedrooms": None,
                "area_min": None,
                "purpose": None,
                "finishing": None,
                "delivery_preference": None,
                "other_preferences": [],
            }
        ),
    )

    result = llm.extract_requirements("عايز أقل مقدم")
    assert result.down_payment_max is None
    assert llm.LOWEST_DOWN_PAYMENT_PREFERENCE in result.other_preferences


@pytest.mark.parametrize("provider", ["openrouter", "openai", "ollama"])
@pytest.mark.parametrize("failure", ["timeout", "server", "malformed"])
def test_provider_failures_use_grounded_deterministic_fallback(
    monkeypatch, provider, failure
) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config(provider))
    adapter = {
        "openrouter": "_openrouter_generate",
        "openai": "_openai_generate",
        "ollama": "_ollama_generate",
    }[provider]

    if failure == "timeout":
        def response(*args, **kwargs):
            raise llm.LLMTimeoutError("provider timed out")
    elif failure == "server":
        def response(*args, **kwargs):
            raise llm.LLMProviderError("provider unavailable")
    else:
        def response(*args, **kwargs):
            return "not valid json"
    monkeypatch.setattr(llm, adapter, response)

    result = llm.extract_requirements("apartment under 3 million")
    assert result.property_type == "Apartment"
    assert result.budget_max == 3_000_000
    assert result.down_payment_max is None


def test_openai_api_failure_is_wrapped(monkeypatch) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config("openai"))
    client = FakeOpenAIClient(error=RuntimeError("paid API unavailable"))
    with pytest.raises(llm.LLMProviderError) as error:
        llm.generate_answer("hello", openai_client=client)
    assert "paid API unavailable" not in error.value.public_message


def test_invalid_provider_has_clear_configuration_error(monkeypatch) -> None:
    monkeypatch.setattr(llm, "get_config", lambda: fake_config("unsupported"))
    with pytest.raises(llm.LLMConfigurationError) as error:
        llm.generate_answer("hello")
    assert "Expected 'openrouter', 'openai', or 'ollama'" in str(error.value)


def test_shared_timeout_configures_ollama_when_no_specific_override(
    monkeypatch,
) -> None:
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "6")
    monkeypatch.delenv("OLLAMA_TIMEOUT_SECONDS", raising=False)
    config_module.get_config.cache_clear()
    try:
        config = config_module.get_config()
        assert config.llm_timeout_seconds == 6
        assert config.ollama_timeout_seconds == 6
    finally:
        config_module.get_config.cache_clear()
