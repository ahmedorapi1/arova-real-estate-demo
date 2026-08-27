from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest
from google.oauth2 import service_account

import src.config as config_module
import src.sheets as sheets


SERVICE_ACCOUNT_INFO = {
    "type": "service_account",
    "project_id": "placeholder-project",
    "private_key_id": "placeholder-key-id",
    "private_key": "-----BEGIN PRIVATE KEY-----\nPLACEHOLDER\n-----END PRIVATE KEY-----\n",
    "client_email": "service-account@example.iam.gserviceaccount.com",
    "client_id": "placeholder-client-id",
    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
    "token_uri": "https://oauth2.googleapis.com/token",
    "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
    "client_x509_cert_url": "https://www.googleapis.com/robot/v1/metadata/x509/placeholder",
    "universe_domain": "googleapis.com",
}


def test_streamlit_service_account_secret_is_detected(monkeypatch) -> None:
    monkeypatch.setattr(
        config_module,
        "_secret_mapping",
        lambda name: dict(SERVICE_ACCOUNT_INFO) if name == "google_service_account" else {},
    )
    monkeypatch.setenv("GOOGLE_SPREADSHEET_ID", "existing-sheet-id")
    monkeypatch.setenv("GOOGLE_CREDENTIALS_JSON", "")
    config_module.get_config.cache_clear()
    try:
        config = config_module.get_config()
        assert config.google_service_account == SERVICE_ACCOUNT_INFO
        assert config.has_google_config
    finally:
        config_module.get_config.cache_clear()


def test_service_account_dictionary_is_passed_with_sheets_scope(monkeypatch) -> None:
    captured = {}
    credential = object()

    def fake_from_service_account_info(info, scopes):
        captured["info"] = info
        captured["scopes"] = scopes
        return credential

    monkeypatch.setattr(
        service_account.Credentials,
        "from_service_account_info",
        staticmethod(fake_from_service_account_info),
    )
    monkeypatch.setattr(
        sheets,
        "build_google_credentials",
        lambda *args, **kwargs: pytest.fail("local OAuth fallback must not run"),
    )

    result = sheets.build_google_sheets_credentials(
        service_account_info=SERVICE_ACCOUNT_INFO,
        raw_credentials='{"type":"authorized_user"}',
        scopes=[sheets.GoogleSheetsRepository.SHEETS_SCOPE],
    )

    assert result is credential
    assert captured["info"] == SERVICE_ACCOUNT_INFO
    assert captured["info"] is not SERVICE_ACCOUNT_INFO
    assert captured["scopes"] == [sheets.GoogleSheetsRepository.SHEETS_SCOPE]


def test_local_oauth_file_or_json_fallback_remains_supported(monkeypatch) -> None:
    captured = {}
    credential = object()

    def fake_local_builder(raw_credentials, scopes):
        captured["raw_credentials"] = raw_credentials
        captured["scopes"] = scopes
        return credential

    monkeypatch.setattr(sheets, "build_google_credentials", fake_local_builder)
    result = sheets.build_google_sheets_credentials(
        service_account_info={},
        raw_credentials="token.json",
        scopes=[sheets.GoogleSheetsRepository.SHEETS_SCOPE],
    )

    assert result is credential
    assert captured == {
        "raw_credentials": "token.json",
        "scopes": [sheets.GoogleSheetsRepository.SHEETS_SCOPE],
    }


def test_missing_google_sheets_credentials_fail_safely(caplog) -> None:
    caplog.set_level(logging.ERROR, logger=sheets.logger.name)

    with pytest.raises(sheets.GoogleSheetsConfigurationError) as error:
        sheets.build_google_sheets_credentials(
            service_account_info={},
            raw_credentials="",
            scopes=[sheets.GoogleSheetsRepository.SHEETS_SCOPE],
        )

    assert str(error.value) == "Google Sheets credentials are not configured."
    assert "credentials are not configured" in caplog.text


def test_repository_factory_missing_credentials_fails_safely(caplog) -> None:
    config = SimpleNamespace(
        data_mode="google_sheets",
        spreadsheet_id="existing-sheet-id",
        google_credentials_json="",
        google_service_account={},
    )
    caplog.set_level(logging.ERROR, logger=sheets.logger.name)

    with pytest.raises(sheets.GoogleSheetsConfigurationError) as error:
        sheets.make_repository(config)

    assert str(error.value) == "Google Sheets mode requires Google credentials."
    assert "requires Streamlit Service Account secrets or local OAuth" in caplog.text


def test_invalid_credentials_never_expose_private_key(monkeypatch, caplog) -> None:
    private_key_sentinel = "TOP-SECRET-PRIVATE-KEY-MATERIAL"
    info = {**SERVICE_ACCOUNT_INFO, "private_key": private_key_sentinel}

    def fail_without_echoing_credentials(info, scopes):
        raise ValueError(private_key_sentinel)

    monkeypatch.setattr(
        service_account.Credentials,
        "from_service_account_info",
        staticmethod(fail_without_echoing_credentials),
    )
    caplog.set_level(logging.ERROR, logger=sheets.logger.name)

    with pytest.raises(sheets.GoogleSheetsConfigurationError) as error:
        sheets.build_google_sheets_credentials(
            service_account_info=info,
            raw_credentials="",
            scopes=[sheets.GoogleSheetsRepository.SHEETS_SCOPE],
        )

    assert private_key_sentinel not in str(error.value)
    assert private_key_sentinel not in caplog.text


def test_make_repository_passes_existing_sheet_id_and_service_account(
    monkeypatch,
) -> None:
    captured = {}
    repository = object()

    def fake_repository(spreadsheet_id, raw_credentials="", **kwargs):
        captured["spreadsheet_id"] = spreadsheet_id
        captured["raw_credentials"] = raw_credentials
        captured.update(kwargs)
        return repository

    monkeypatch.setattr(sheets, "GoogleSheetsRepository", fake_repository)
    config = SimpleNamespace(
        data_mode="google_sheets",
        spreadsheet_id="existing-sheet-id",
        google_credentials_json="local-token.json",
        google_service_account=SERVICE_ACCOUNT_INFO,
    )

    result = sheets.make_repository(config)

    assert result is repository
    assert captured == {
        "spreadsheet_id": "existing-sheet-id",
        "raw_credentials": "local-token.json",
        "service_account_info": SERVICE_ACCOUNT_INFO,
    }
