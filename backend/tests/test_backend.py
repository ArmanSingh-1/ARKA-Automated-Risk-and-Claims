import pytest
import requests
from fastapi.testclient import TestClient

import main
from app.services import risk_assessment, trigger_monitor
from app.services.api_clients import aqi_client, traffic_client, weather_client
from app.services.risk_scoring import premium_tier_for, risk_score_from_income


@pytest.fixture(scope="module")
def client():
    risk_assessment.train_if_missing()
    assert risk_assessment.models_loaded()
    with TestClient(main.app) as c:
        yield c


# ── BUG-07: tier 1 reachable ────────────────────────────────────────────────
def test_tier_boundaries():
    assert premium_tier_for(35) == 1 and premium_tier_for(36) == 2
    assert premium_tier_for(65) == 2 and premium_tier_for(66) == 3


def test_high_income_gets_tier_one(client):
    r = client.post("/api/risk/predict-user", json={"weekly_income": 100000})
    assert r.status_code == 200 and r.json()["premium_tier"] == 1


# ── BUG-06: null / invalid inputs ───────────────────────────────────────────
def test_null_hours_ok(client):
    r = client.post("/api/risk/predict-user",
                    json={"deliveries": 100, "hours": None, "weekly_income": 5000, "platform": "zepto"})
    assert r.status_code == 200 and r.json()["status"] == "success"


@pytest.mark.parametrize("body", [{"hours": 500}, {"hours": "abc"}, {"deliveries": -3}])
def test_invalid_input_is_422(client, body):
    assert client.post("/api/risk/predict-user", json=body).status_code == 422


# ── BUG-08: realistic prediction ────────────────────────────────────────────
def test_prediction_is_realistic(client):
    r = client.post("/api/risk/predict-user", json={"deliveries": 100, "hours": 40, "platform": "zepto"})
    assert 5000 <= r.json()["predicted_weekly_income_inr"] <= 16000


def test_no_feature_name_warning(client, recwarn):
    client.get("/api/risk/predict-demo")
    assert not [w for w in recwarn if "feature names" in str(w.message)]


# ── BUG-10: honest status codes ─────────────────────────────────────────────
def test_models_missing_is_503(client, monkeypatch):
    monkeypatch.setattr(risk_assessment, "global_model", None)
    assert client.get("/api/risk/predict-demo").status_code == 503
    h = client.get("/health")
    assert h.status_code == 503 and h.json()["status"] == "degraded"


# ── BUG-05: run-now protected ───────────────────────────────────────────────
def test_run_now_requires_admin(client, monkeypatch):
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)     # backend/.env may define one (load_dotenv)
    assert client.post("/api/trigger/run-now").status_code == 503      # no key configured -> disabled
    monkeypatch.setenv("ADMIN_API_KEY", "s3cret")
    assert client.post("/api/trigger/run-now").status_code == 401
    assert client.post("/api/trigger/run-now", headers={"X-Admin-Token": "nope"}).status_code == 401


def test_enroll_requires_login(client):
    assert client.post("/api/policy/enroll", json={"plan_id": "weekly"}).status_code == 401
    assert client.post("/api/policy/enroll", json={"plan_id": "free"},
                       headers={"Authorization": "Bearer x"}).status_code in (401, 422, 503)


# ── BUG-12 / 21: timeouts, no key leaks, AQI '-' ────────────────────────────
def test_clients_use_timeout(monkeypatch):
    seen = []

    class R:
        def raise_for_status(self): pass
        def json(self): return {"current": {}, "status": "ok", "data": {"aqi": "-"}, "flowSegmentData": {}}

    monkeypatch.setattr(requests, "get", lambda *a, **k: seen.append(k) or R())
    monkeypatch.setenv("WEATHER_API_KEY", "k"); monkeypatch.setenv("AQI_API_KEY", "k"); monkeypatch.setenv("TRAFFIC_API_KEY", "k")
    weather_client.fetch_weather_data(1, 2); aqi_client.fetch_aqi_data(1, 2); traffic_client.fetch_traffic_data(1, 2)
    assert len(seen) == 3 and all(k.get("timeout") for k in seen)


def test_aqi_dash_is_no_data(monkeypatch):
    class R:
        def raise_for_status(self): pass
        def json(self): return {"status": "ok", "data": {"aqi": "-"}}
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    monkeypatch.setenv("AQI_API_KEY", "k")
    assert aqi_client.fetch_aqi_data(1, 2) == {}


def test_error_logs_do_not_leak_key(monkeypatch, caplog):
    def boom(*a, **k): raise requests.ConnectionError("https://x/?key=SECRETKEY")
    monkeypatch.setattr(requests, "get", boom)
    monkeypatch.setenv("WEATHER_API_KEY", "SECRETKEY")
    assert weather_client.fetch_weather_data(1, 2) == {}
    assert "SECRETKEY" not in caplog.text


# ── BUG-11: no fabricated zeros ─────────────────────────────────────────────
def test_missing_data_is_null_not_zero(monkeypatch):
    zone = trigger_monitor.ZONES_TO_MONITOR[0]
    monkeypatch.setattr(trigger_monitor, "fetch_weather_data", lambda *a: {})
    monkeypatch.setattr(trigger_monitor, "fetch_aqi_data", lambda *a: {})
    monkeypatch.setattr(trigger_monitor, "fetch_traffic_data", lambda *a: {})
    assert trigger_monitor._build_record(zone, "now") is None          # nothing at all -> skip

    monkeypatch.setattr(trigger_monitor, "fetch_aqi_data", lambda *a: {"aqi_index": 80})
    rec = trigger_monitor._build_record(zone, "now")
    assert rec["aqi_index"] == 80 and rec["temperature_c"] is None and rec["roadclosure"] is None
