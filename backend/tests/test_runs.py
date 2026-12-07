from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)

TODOS = [
    {"content": "CLM-1004: work the claim", "status": "done"},
    {"content": "CLM-1001: work the claim", "status": "in_progress"},
    {"content": "Check for missed claims", "status": "to_do"},
]


def test_no_run_yet():
    response = client.get("/api/runs/current")
    assert (response.status_code, response.json()) == (200, None)


def test_a_run_with_its_todos_and_summary():
    run = client.post("/api/runs", json={"cap": 5}).json()
    assert (run["cap"], run["todos"], run["summary"]) == (5, [], None)
    assert run["started_at"]
    assert client.get("/api/runs/current").json() == run

    path = f"/api/runs/{run['run_id']}"
    assert client.put(f"{path}/todos", json={"todos": TODOS}).json()["todos"] == TODOS
    shorter = TODOS[:1] + [{"content": "CLM-1001", "status": "for_handler"}]
    client.put(f"{path}/todos", json={"todos": shorter})
    assert client.get("/api/runs/current").json()["todos"] == shorter

    finished = client.post(f"{path}/finish", json={"summary": "Two claims."}).json()
    assert finished["summary"] == "Two claims."
    assert finished["finished_at"]


def test_the_latest_run_is_current():
    client.post("/api/runs", json={"cap": 5})
    latest = client.post("/api/runs", json={"cap": 2}).json()
    assert client.get("/api/runs/current").json()["run_id"] == latest["run_id"]


def test_run_rules():
    assert client.post("/api/runs", json={"cap": 0}).status_code == 422
    run_id = client.post("/api/runs", json={"cap": 1}).json()["run_id"]
    bad = {"todos": [{"content": "x", "status": "maybe"}]}
    assert client.put(f"/api/runs/{run_id}/todos", json=bad).status_code == 422
    assert client.put("/api/runs/99/todos", json={"todos": []}).status_code == 404
    assert client.post("/api/runs/99/finish", json={"summary": "x"}).status_code == 404
