"""Unit and integration tests for the Job Watcher Dashboard and Scheduler."""
import json
import pytest
from dashboard import app, sync_state, sync_lock, scheduler, start_sync_if_not_running


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_dashboard_home(client):
    """Verify that dashboard index HTML page loads with HTTP 200."""
    response = client.get("/")
    assert response.status_code == 200
    assert b"Job Watcher" in response.data
    assert b"Fetch &lt; 1h / &lt; 30 apps" in response.data
    assert b"Fetch &lt; 2h / &lt; 100 apps" in response.data
    assert b"Last 24 Hours" in response.data
    assert b"Last 3" in response.data


def test_api_jobs_preserves_history_and_views(client):
    """Verify /api/jobs returns historical master, 24-hour, and 4-hour records."""
    response = client.get("/api/jobs")
    assert response.status_code == 200
    data = response.get_json()
    assert "all_jobs" in data
    assert "jobs_24h" in data
    assert "jobs_4h" in data
    assert "stats" in data
    assert isinstance(data["all_jobs"], list)
    assert isinstance(data["jobs_24h"], list)
    assert isinstance(data["jobs_4h"], list)

    # Master archive preserves historical records permanently
    assert data["stats"]["total_all"] >= data["stats"]["total_24h"]
    assert data["stats"]["total_24h"] >= data["stats"]["total_4h"]

    # Check job schema
    if data["all_jobs"]:
        job = data["all_jobs"][0]
        assert "source" in job
        assert "title" in job
        assert "company" in job
        assert "url" in job
        assert job["url"].startswith("http")


def test_api_sync_status_and_scheduler(client):
    """Verify /api/sync/status includes scheduler state and next run timestamp."""
    response = client.get("/api/sync/status")
    assert response.status_code == 200
    data = response.get_json()
    assert "status" in data
    assert "platforms" in data
    assert "logs" in data
    assert "scheduler_running" in data
    assert "next_scheduled_run" in data
    assert data["status"] in ("idle", "running", "completed", "failed")

    # If scheduler is active, next_scheduled_run must be an ISO timestamp
    if data["scheduler_running"]:
        assert data["next_scheduled_run"] is not None
        assert "T" in data["next_scheduled_run"]


def test_prevent_concurrent_sync(client):
    """Verify that triggering sync while another is active returns HTTP 409."""
    # Acquire lock simulating an active sync
    acquired = sync_lock.acquire(blocking=False)
    assert acquired is True
    try:
        response = client.post("/api/sync")
        assert response.status_code == 409
        data = response.get_json()
        assert data["status"] == "already_running"

        # Also verify scheduler background helper skips overlapping execution
        assert start_sync_if_not_running() is False
    finally:
        sync_lock.release()


def test_sync_rejects_unknown_mode(client):
    response = client.post("/api/sync", json={"mode": "24h"})
    assert response.status_code == 400
    assert response.get_json()["status"] == "invalid_mode"


def test_sync_mode_is_passed_to_worker(monkeypatch, client):
    import dashboard
    calls = []
    monkeypatch.setattr(dashboard, "start_sync_if_not_running", lambda mode="1h": calls.append(mode) or True)
    response = client.post("/api/sync", json={"mode": "2h"})
    assert response.status_code == 200
    assert calls == ["2h"]
