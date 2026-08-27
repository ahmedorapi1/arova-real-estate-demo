from __future__ import annotations

from pathlib import Path

import pytest

from src.sheets import DemoCsvRepository


@pytest.fixture()
def demo_repository(tmp_path: Path) -> DemoCsvRepository:
    root = Path(__file__).resolve().parent.parent
    return DemoCsvRepository(
        root / "data" / "demo_properties.csv",
        root / "data" / "demo_projects.csv",
        tmp_path / "leads.csv",
    )


@pytest.fixture()
def properties(demo_repository: DemoCsvRepository):
    return demo_repository.load_properties()


@pytest.fixture()
def projects(demo_repository: DemoCsvRepository):
    return demo_repository.load_projects()

