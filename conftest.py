import pytest


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    """Give every test a fresh database, seeded from data/ on first use."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "test.db"))
