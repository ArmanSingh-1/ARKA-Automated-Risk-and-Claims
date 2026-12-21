"""Deployment-related behaviour: scheduler switch and health reporting."""
import pytest
from fastapi.testclient import TestClient

import main
from app.services import risk_assessment


@pytest.fixture()
def make_client(monkeypatch):
    risk_assessment.train_if_missing()
    # Pretend the database is reachable so /health isolates the scheduler logic.
    monkeypatch.setattr(main, "_database_ok", lambda: True)

    def _make():
        return TestClient(main.app)

    return _make


@pytest.mark.parametrize("value", ["false", "0", "no", "OFF"])
def test_scheduler_can_be_disabled(monkeypatch, value):
    monkeypatch.setenv("ENABLE_SCHEDULER", value)
    assert main.scheduler_enabled() is False


@pytest.mark.parametrize("value", [None, "true", "1", "yes"])
def test_scheduler_enabled_by_default(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("ENABLE_SCHEDULER", raising=False)
    else:
        monkeypatch.setenv("ENABLE_SCHEDULER", value)
    assert main.scheduler_enabled() is True


def test_health_ok_without_scheduler_in_external_cron_mode(make_client, monkeypatch):
    monkeypatch.setenv("ENABLE_SCHEDULER", "false")
    with make_client() as c:
        r = c.get("/health")
    body = r.json()
    assert r.status_code == 200 and body["status"] == "ok"
    assert body["scheduler_mode"] == "external-cron"
    assert main.scheduler is None


def test_health_reports_internal_scheduler(make_client, monkeypatch):
    monkeypatch.setenv("ENABLE_SCHEDULER", "true")
    with make_client() as c:
        r = c.get("/health")
    assert r.status_code == 200 and r.json()["scheduler_mode"] == "internal"
    assert r.json()["scheduler_running"] is True


def test_liveness_root_is_always_200(make_client):
    with make_client() as c:
        assert c.get("/").status_code == 200
