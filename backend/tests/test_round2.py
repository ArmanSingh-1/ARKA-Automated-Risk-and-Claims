import threading
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
import requests
from fastapi.testclient import TestClient

import main
from app.db import supabase_client
from app.services import policy, risk_assessment, trigger_monitor
from app.services.api_clients import traffic_client, weather_client


@pytest.fixture(scope="module")
def client():
    risk_assessment.train_if_missing()
    with TestClient(main.app) as c:
        yield c


# ── NEW-01: explicit zeros are real values ─────────────────────────────────
def test_zero_income_is_not_replaced_by_prediction(client):
    r = client.post("/api/risk/predict-user", json={"weekly_income": 0, "deliveries": 0, "hours": 0})
    assert r.status_code == 200
    assert r.json()["risk_score"] == 90          # income 0 -> highest risk (was: silently the predicted income)


# ── NEW-02: cooldown only after providers were really called ──────────────
def test_cooldown_not_burned_by_unconfigured_or_busy(client, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "k")
    h = {"X-Admin-Token": "k"}
    main._last_manual_run = 0.0

    def env_fail(): raise EnvironmentError("not configured")
    monkeypatch.setattr(trigger_monitor, "run_and_record", env_fail)
    assert client.post("/api/trigger/run-now", headers=h).status_code == 503
    assert client.post("/api/trigger/run-now", headers=h).status_code == 503      # NOT 429

    def busy(): raise trigger_monitor.CycleAlreadyRunning("busy")
    monkeypatch.setattr(trigger_monitor, "run_and_record", busy)
    assert client.post("/api/trigger/run-now", headers=h).status_code == 409

    monkeypatch.setattr(trigger_monitor, "run_and_record", lambda: {"inserted": 5, "skipped_zones": []})
    assert client.post("/api/trigger/run-now", headers=h).status_code == 200
    assert client.post("/api/trigger/run-now", headers=h).status_code == 429      # now rate-limited
    main._last_manual_run = 0.0


# ── NEW-07 / NEW-08 ────────────────────────────────────────────────────────
def test_row_with_none_values_has_no_nan():
    row = risk_assessment._row({"deliveries": None, "hours": None, "rating": float("nan")})
    assert np.isfinite(row).all()
    assert risk_assessment.calculate_personalized_baseline([], {"hours": None, "deliveries": 90}) > 0


@pytest.mark.parametrize("payload", [{"current": []}, {"current": "error"}])
def test_weather_non_dict_is_empty(monkeypatch, payload):
    class R:
        def raise_for_status(self): pass
        def json(self): return payload
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    monkeypatch.setenv("WEATHER_API_KEY", "k")
    assert weather_client.fetch_weather_data(1, 2) == {}


def test_traffic_non_dict_is_empty(monkeypatch):
    class R:
        def raise_for_status(self): pass
        def json(self): return {"flowSegmentData": "error"}
    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    monkeypatch.setenv("TRAFFIC_API_KEY", "k")
    assert traffic_client.fetch_traffic_data(1, 2) == {}


# ── NEW-10: one client even under concurrent cold start ───────────────────
def test_supabase_client_created_once(monkeypatch):
    calls = []
    monkeypatch.setattr(supabase_client, "_supabase_client", None)
    monkeypatch.setattr(supabase_client, "create_client", lambda u, k: calls.append(1) or object())
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_" + "x" * 30)
    threads = [threading.Thread(target=supabase_client.get_supabase) for _ in range(12)]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert len(calls) == 1


def test_stale_supabase_library_is_explained(monkeypatch):
    monkeypatch.setattr(supabase_client, "version", lambda _: "2.8.0")
    with pytest.raises(EnvironmentError, match="uv sync"):
        supabase_client._check_library_version()


# ── OPEN-01: one pricing model ─────────────────────────────────────────────
def test_pricing_formulas():
    assert policy.weekly_premium(9500, 1) == 95 and policy.weekly_premium(7200, 2) == 144
    assert policy.period_premium(9500, 1, "weekly") == 95
    assert policy.period_premium(9500, 1, "daily") == 14            # 95 / 7
    assert policy.period_premium(9500, 1, "monthly") == 407         # 95 * 30 / 7
    assert policy.weekly_premium(9550, 1) == 96                     # half rounds UP (matches JS Math.round)


# ── OPEN-02 / OPEN-05: payment gate, extension, weeks_paid ────────────────
class FakeSB:
    def __init__(self, profile): self.profile, self.updates = profile, []
    def table(self, _): return self
    def select(self, *_): return self
    def eq(self, *_): return self
    def is_(self, *_): return self
    def limit(self, *_): return self
    def update(self, d): self.updates.append(d); self.profile = {**self.profile, **d}; return self
    def execute(self):
        class R: pass
        r = R(); r.data = [self.profile]; return r


def _enroll(monkeypatch, profile, plan="weekly", tier=None, mode="sandbox"):
    sb = FakeSB(profile)
    monkeypatch.setattr(policy, "get_supabase", lambda: sb)
    monkeypatch.setenv("PAYMENT_MODE", mode)
    return policy.enroll_user("u1", plan, tier), sb


def test_payment_fails_closed_by_default(monkeypatch):
    monkeypatch.delenv("PAYMENT_MODE", raising=False)
    monkeypatch.setattr(policy, "get_supabase", lambda: FakeSB({"avg_weekly_income": 9500}))
    with pytest.raises(policy.PaymentsNotConfigured):
        policy.enroll_user("u1", "weekly")


def test_enroll_missing_income(monkeypatch):
    with pytest.raises(policy.IncomeMissing):
        _enroll(monkeypatch, {"avg_weekly_income": None})


def test_enroll_prices_from_server_income_and_tier(monkeypatch):
    out, sb = _enroll(monkeypatch, {"avg_weekly_income": 9500}, "weekly", tier=2)
    assert out["plan_premium_inr"] == 190 and out["premium_tier"] == 2 and out["weeks_paid"] == 1


def test_default_tier_is_recommended(monkeypatch):
    out, _ = _enroll(monkeypatch, {"avg_weekly_income": 9500}, "weekly")
    assert out["premium_tier"] == 1 and out["risk_score"] == 35


def test_renewal_extends_and_accumulates_weeks(monkeypatch):
    now = datetime.now(timezone.utc)
    expiry = now + timedelta(days=3)
    profile = {"avg_weekly_income": 9500, "policy_status": "active", "coverage_days_paid": 77,
               "plan_start_date": (now - timedelta(days=60)).isoformat(), "plan_expires_at": expiry.isoformat()}
    out, sb = _enroll(monkeypatch, profile, "monthly")
    new_exp = datetime.fromisoformat(out["plan_expires_at"])
    assert abs((new_exp - (expiry + timedelta(days=30))).total_seconds()) < 1      # extended, not reset
    assert out["plan_start_date"] == profile["plan_start_date"]
    assert out["weeks_paid"] == (77 + 30) // 7                                     # 15


def test_expired_policy_restarts_from_now(monkeypatch):
    old = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    out, _ = _enroll(monkeypatch, {"avg_weekly_income": 9500, "policy_status": "active", "plan_expires_at": old,
                                   "coverage_days_paid": 0}, "daily")
    assert datetime.fromisoformat(out["plan_expires_at"]) > datetime.now(timezone.utc)
    assert out["weeks_paid"] == 0                                                  # 1 day < 1 full week
