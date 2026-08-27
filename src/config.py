from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any


try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


ROOT_DIR = Path(__file__).resolve().parent.parent


def _secret(name: str, default: Any = "") -> Any:
    if name in os.environ:
        return os.environ[name]
    try:
        import streamlit as st

        return st.secrets.get(name, default)
    except Exception:
        return default


def _secret_mapping(name: str) -> dict[str, Any]:
    """Read a nested Streamlit Secrets table without persisting or logging it."""
    try:
        import streamlit as st

        value = st.secrets.get(name, {})
        return dict(value) if value else {}
    except Exception:
        return {}


@dataclass(frozen=True)
class BrandConfig:
    company_name: str
    short_name: str
    logo_url: str
    company_email: str
    phone: str
    location: str
    description: str
    page_title: str
    primary_color: str
    accent_color: str


@dataclass(frozen=True)
class AppConfig:
    brand: BrandConfig
    data_mode: str
    spreadsheet_id: str
    google_credentials_json: str
    google_service_account: dict[str, Any]
    gmail_sender: str
    llm_provider: str
    llm_timeout_seconds: float
    openrouter_api_key: str
    openrouter_model: str
    openrouter_site_url: str
    openrouter_app_name: str
    ollama_base_url: str
    ollama_model: str
    ollama_health_timeout_seconds: float
    ollama_timeout_seconds: float
    openai_api_key: str
    openai_model: str
    inventory_cache_ttl: int
    demo_properties_path: Path
    demo_projects_path: Path
    demo_leads_path: Path

    @property
    def has_google_config(self) -> bool:
        return bool(
            self.spreadsheet_id
            and (self.google_service_account or self.google_credentials_json)
        )


@lru_cache(maxsize=1)
def get_config() -> AppConfig:
    llm_timeout_seconds = float(_secret("LLM_TIMEOUT_SECONDS", 6))
    brand = BrandConfig(
        company_name=str(_secret("COMPANY_NAME", "AROVA Developments")),
        short_name=str(_secret("COMPANY_SHORT_NAME", "AROVA")),
        logo_url=str(_secret("COMPANY_LOGO_URL", "")),
        company_email=str(_secret("COMPANY_EMAIL", "sales@example.com")),
        phone=str(_secret("COMPANY_PHONE", "+20 100 123 4567")),
        location=str(_secret("COMPANY_LOCATION", "Cairo, Egypt")),
        description=str(
            _secret(
                "COMPANY_DESCRIPTION",
                "وحدات مختارة بعناية وفرص سكن واستثمار في مختلف أنحاء مصر.",
            )
        ),
        page_title=str(_secret("PAGE_TITLE", "AqarFlow | لاقي الوحدة المناسبة ليك")),
        primary_color=str(_secret("PRIMARY_COLOR", "#0F172A")),
        accent_color=str(_secret("ACCENT_COLOR", "#C9A55C")),
    )
    return AppConfig(
        brand=brand,
        data_mode=str(_secret("DATA_MODE", "demo")).lower(),
        spreadsheet_id=str(_secret("GOOGLE_SPREADSHEET_ID", "")),
        google_credentials_json=str(_secret("GOOGLE_CREDENTIALS_JSON", "")),
        google_service_account=_secret_mapping("google_service_account"),
        gmail_sender=str(_secret("GMAIL_SENDER", "")),
        llm_provider=str(_secret("LLM_PROVIDER", "ollama")).strip().lower(),
        llm_timeout_seconds=llm_timeout_seconds,
        openrouter_api_key=str(_secret("OPENROUTER_API_KEY", "")),
        openrouter_model=str(_secret("OPENROUTER_MODEL", "openrouter/free")),
        openrouter_site_url=str(_secret("OPENROUTER_SITE_URL", "")),
        openrouter_app_name=str(_secret("OPENROUTER_APP_NAME", "AqarFlow")),
        ollama_base_url=str(_secret("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/"),
        ollama_model=str(_secret("OLLAMA_MODEL", "granite3.3:latest")),
        ollama_health_timeout_seconds=float(_secret("OLLAMA_HEALTH_TIMEOUT_SECONDS", 3)),
        ollama_timeout_seconds=float(
            _secret("OLLAMA_TIMEOUT_SECONDS", llm_timeout_seconds)
        ),
        openai_api_key=str(_secret("OPENAI_API_KEY", "")),
        openai_model=str(_secret("OPENAI_MODEL", "")),
        inventory_cache_ttl=int(_secret("INVENTORY_CACHE_TTL", 300)),
        demo_properties_path=ROOT_DIR / "data" / "demo_properties.csv",
        demo_projects_path=ROOT_DIR / "data" / "demo_projects.csv",
        demo_leads_path=ROOT_DIR / "data" / "demo_leads.csv",
    )


def parse_google_credentials(raw_value: str) -> dict[str, Any]:
    """Accept a JSON secret or a path for convenient local development."""
    value = raw_value.strip()
    if not value:
        return {}
    if value.startswith("{"):
        return json.loads(value)
    return json.loads(Path(value).expanduser().read_text(encoding="utf-8"))
