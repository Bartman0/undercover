import pytest
from fastapi.testclient import TestClient

from agent import main
from backend.main import app


@pytest.fixture(autouse=True)
def backend(monkeypatch):
    """Use the backend in this process with no waits, and never the real model."""
    monkeypatch.setattr(main, "backend", lambda: TestClient(app))
    monkeypatch.setattr(main, "RETRY_DELAY", 0)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
