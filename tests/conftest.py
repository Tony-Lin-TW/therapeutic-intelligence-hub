import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture
def curated(tmp_path, monkeypatch):
    """Point data_curated at an empty folder so tests never touch real data."""
    from hub import database, store

    monkeypatch.setattr(store, "CURATED", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "knowledge.db")
    monkeypatch.setattr(database, "JSONL_PATH", tmp_path / "knowledge.jsonl")
    monkeypatch.setattr(database.connect, "__defaults__", (tmp_path / "knowledge.db",))
    monkeypatch.setattr(database.build, "__defaults__", (tmp_path / "knowledge.db", None))
    return tmp_path
