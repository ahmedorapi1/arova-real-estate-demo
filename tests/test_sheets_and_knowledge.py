from __future__ import annotations

from src.knowledge import answer_project_question
from src.models import Lead
from src.sheets import GoogleSheetsRepository


class Executable:
    def __init__(self, value):
        self.value = value

    def execute(self):
        return self.value


class FakeValues:
    def __init__(self):
        self.append_body = None
        self.get_kwargs = None
        self.append_kwargs = None

    def get(self, **kwargs):
        self.get_kwargs = kwargs
        if "Properties" in kwargs["range"]:
            return Executable(
                {
                    "values": [
                        ["property_id", "title", "status", "price"],
                        ["T001", "Test Home", "Available", "1000000"],
                    ]
                }
            )
        return Executable({"values": []})

    def append(self, **kwargs):
        self.append_kwargs = kwargs
        self.append_body = kwargs["body"]
        return Executable({"updates": {"updatedRows": 1}})


class FakeService:
    def __init__(self):
        self.values_api = FakeValues()

    def spreadsheets(self):
        return self

    def values(self):
        return self.values_api


def test_google_sheet_abstraction_reads_headers_and_appends_lead() -> None:
    service = FakeService()
    repository = GoogleSheetsRepository("sheet-id", "", service=service)
    properties = repository.load_properties()
    assert properties[0].property_id == "T001"
    assert properties[0].status == "Available"
    assert service.values_api.get_kwargs["spreadsheetId"] == "sheet-id"
    assert service.values_api.get_kwargs["range"] == "'Properties'!A:ZZ"
    lead = Lead("L1", "now", "A", "01000000000", None, None, "", "", None, "", "", "", "", None, "New", "Summary")
    repository.save_lead(lead)
    assert service.values_api.append_kwargs["spreadsheetId"] == "sheet-id"
    assert service.values_api.append_kwargs["range"] == "'Leads'!A:Q"
    assert service.values_api.append_body == {"values": [lead.as_row()]}
    assert service.values_api.append_body["values"][0][4:6] == ["", ""]


def test_project_answers_never_invent_unlisted_clubhouse(projects) -> None:
    palm_gate = next(project for project in projects if project.project_id == "PRJ003")
    answer = answer_project_question("Does it have a clubhouse?", palm_gate)
    assert "not listed" in answer
    assert "Yes" not in answer


def test_project_answers_use_supplied_amenities(projects) -> None:
    serein = next(project for project in projects if project.project_id == "PRJ001")
    answer = answer_project_question("What amenities are available?", serein)
    assert "Clubhouse" in answer
    assert "Swimming pools" in answer
