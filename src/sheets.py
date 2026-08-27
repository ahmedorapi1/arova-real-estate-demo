from __future__ import annotations

import csv
from dataclasses import asdict
from pathlib import Path
from typing import Any, Protocol, Sequence

from src.config import AppConfig, parse_google_credentials
from src.models import Lead, Project, Property


LEAD_HEADERS = list(asdict(Lead("", "", "", "", None, None, "", "", None, "", "", "", "", None, "", "")).keys())


class InventoryRepository(Protocol):
    def load_properties(self) -> list[Property]: ...

    def load_projects(self) -> list[Project]: ...

    def save_lead(self, lead: Lead) -> None: ...


class DemoCsvRepository:
    def __init__(self, properties_path: Path, projects_path: Path, leads_path: Path):
        self.properties_path = properties_path
        self.projects_path = projects_path
        self.leads_path = leads_path

    @staticmethod
    def _read(path: Path) -> list[dict[str, str]]:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    def load_properties(self) -> list[Property]:
        return [Property.from_mapping(row) for row in self._read(self.properties_path)]

    def load_projects(self) -> list[Project]:
        return [Project.from_mapping(row) for row in self._read(self.projects_path)]

    def save_lead(self, lead: Lead) -> None:
        self.leads_path.parent.mkdir(parents=True, exist_ok=True)
        new_file = not self.leads_path.exists() or self.leads_path.stat().st_size == 0
        with self.leads_path.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            if new_file:
                writer.writerow(LEAD_HEADERS)
            writer.writerow(lead.as_row())


def build_google_credentials(raw_credentials: str, scopes: Sequence[str]):
    info = parse_google_credentials(raw_credentials)
    if info.get("type") == "service_account":
        from google.oauth2 import service_account

        credentials = service_account.Credentials.from_service_account_info(info, scopes=scopes)
        delegated_user = info.get("delegated_user")
        return credentials.with_subject(delegated_user) if delegated_user else credentials

    from google.oauth2.credentials import Credentials

    return Credentials.from_authorized_user_info(info, scopes=scopes)


class GoogleSheetsRepository:
    SHEETS_SCOPE = "https://www.googleapis.com/auth/spreadsheets"

    def __init__(self, spreadsheet_id: str, raw_credentials: str, service: Any | None = None):
        self.spreadsheet_id = spreadsheet_id
        if service is not None:
            self.service = service
        else:
            from googleapiclient.discovery import build

            credentials = build_google_credentials(raw_credentials, [self.SHEETS_SCOPE])
            self.service = build("sheets", "v4", credentials=credentials, cache_discovery=False)

    def _read_tab(self, tab: str) -> list[dict[str, Any]]:
        response = (
            self.service.spreadsheets()
            .values()
            .get(spreadsheetId=self.spreadsheet_id, range=f"'{tab}'!A:ZZ")
            .execute()
        )
        values = response.get("values", [])
        if not values:
            return []
        headers = [str(value).strip() for value in values[0]]
        return [
            {header: row[index] if index < len(row) else "" for index, header in enumerate(headers)}
            for row in values[1:]
            if any(str(cell).strip() for cell in row)
        ]

    def load_properties(self) -> list[Property]:
        return [Property.from_mapping(row) for row in self._read_tab("Properties")]

    def load_projects(self) -> list[Project]:
        return [Project.from_mapping(row) for row in self._read_tab("Projects")]

    def save_lead(self, lead: Lead) -> None:
        (
            self.service.spreadsheets()
            .values()
            .append(
                spreadsheetId=self.spreadsheet_id,
                range="'Leads'!A:Q",
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": [lead.as_row()]},
            )
            .execute()
        )


def make_repository(config: AppConfig) -> InventoryRepository:
    if config.data_mode == "google_sheets":
        if not config.has_google_config:
            raise ValueError("Google Sheets mode requires spreadsheet ID and credentials.")
        return GoogleSheetsRepository(config.spreadsheet_id, config.google_credentials_json)
    return DemoCsvRepository(
        config.demo_properties_path, config.demo_projects_path, config.demo_leads_path
    )

