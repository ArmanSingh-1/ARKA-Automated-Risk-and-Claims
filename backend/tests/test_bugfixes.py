"""Regression tests for the Dec-2026 functional test report (BUG_REPORT.md)."""
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

import main
from app.services import policy, risk_assessment, trigger_monitor
from app.services.api_clients import weather_client


@pytest.fixture(scope="module")
def client():
    risk_assessment.train_if_missing()
    with TestClient(main.app) as c:
        yield c


# ── BUG-06: rainfall window is recorded, 3h preferred ──────────────────────
def _weather(monkeypatch, rain):
    monkeypatch.setenv("WEATHER_API_KEY", "k")
    payload = {"main": {"temp": 30, "feels_like": 31, "humidity": 60}, "wind": {"speed": 1}, "rain": rain}
    monkeypatch.setattr(weather_client, "get_json", lambda *a, **k: payload)
    return weather_client.fetch_weather_data(1, 2)


def test_rain_3h_preferred_and_labelled(monkeypatch):
    out = _weather(monkeypatch, {"1h": 4.0, "3h": 24.0})
    assert out["rainfall_mm"] == 24.0 and out["rainfall_window_h"] == 3


def test_rain_1h_is_labelled(monkeypatch):
    out = _weather(monkeypatch, {"1h": 10.0})
    assert out["rainfall_mm"] == 10.0 and out["rainfall_window_h"] == 1


def test_no_rain_has_no_window(monkeypatch):
    out = _weather(monkeypatch, {})
    assert out["rainfall_mm"] == 0.0 and out["rainfall_window_h"] is None


def test_insert_falls_back_when_column_missing(monkeypatch):
    inserted = []

    class Table:
        def insert(self, rows):
            self.rows = rows
            return self

        def execute(self):
            if any("rainfall_window_h" in r for r in self.rows):
                raise RuntimeError("Could not find the 'rainfall_window_h' column of 'trigger_data'")
            inserted.append(self.rows)
            return type("R", (), {"data": self.rows})()

        def delete(self): return self
        def lt(self, *_): return self

    class SB:
        def table(self, _): return Table()

    monkeypatch.setattr(trigger_monitor, "get_supabase", lambda: SB())
    monkeypatch.setattr(trigger_monitor, "fetch_weather_data",
                        lambda *a: {"temperature_c": 30.0, "rainfall_mm": 1.0, "rainfall_window_h": 1})
    monkeypatch.setattr(trigger_monitor, "fetch_aqi_data", lambda *a: {})
    monkeypatch.setattr(trigger_monitor, "fetch_traffic_data", lambda *a: {})
    out = trigger_monitor.trigger_monitoring_job()
    assert out["inserted"] == len(trigger_monitor.ZONES_TO_MONITOR)
    assert all("rainfall_window_h" not in r for r in inserted[0])


# ── BUG-09: a lock conflict must not overwrite /health's last result ───────
def test_lock_conflict_keeps_last_run(monkeypatch):
    trigger_monitor.last_run.update(at="t0", ok=True, inserted=5, error=None)

    def busy(): raise trigger_monitor.CycleAlreadyRunning("busy")
    monkeypatch.setattr(trigger_monitor, "trigger_monitoring_job", busy)
    with pytest.raises(trigger_monitor.CycleAlreadyRunning):
        trigger_monitor.run_and_record()
    assert trigger_monitor.last_run == {"at": "t0", "ok": True, "inserted": 5, "error": None}


# ── BUG-15: booleans are not numbers ───────────────────────────────────────
@pytest.mark.parametrize("field", ["weekly_income", "deliveries", "hours"])
def test_boolean_rejected_for_numbers(client, field):
    assert client.post("/api/risk/predict-user", json={field: True}).status_code == 422


def test_boolean_rejected_for_tier():
    with pytest.raises(ValidationError):
        main.EnrollRequest.model_validate({"plan_id": "weekly", "premium_tier": True})
    assert main.EnrollRequest.model_validate({"plan_id": "weekly", "premium_tier": 2}).premium_tier == 2


# ── BUG-20: nothing delivered, nothing earned ──────────────────────────────
def test_zero_activity_predicts_zero():
    assert risk_assessment.calculate_personalized_baseline([], {"deliveries": 0, "hours": 0, "zone_risk": 0.7}) == 0.0
    assert risk_assessment.calculate_personalized_baseline([], {"deliveries": 90, "hours": 40}) > 0


# ── BUG-21: bad history rows never crash the prediction ────────────────────
def test_history_without_actual_income_is_ignored():
    week = {"deliveries": 100, "hours": 40, "distance": 285, "zone_risk": 0.6, "rating": 4.8}
    cur = {"deliveries": 100, "hours": 40}
    expected = risk_assessment.calculate_personalized_baseline([], cur)
    assert risk_assessment.calculate_personalized_baseline([dict(week) for _ in range(14)], cur) == expected
    nan_rows = [dict(week, actual_income=float("nan")) for _ in range(14)]
    assert risk_assessment.calculate_personalized_baseline(nan_rows, cur) == expected


def test_valid_history_still_personalises():
    week = {"deliveries": 100, "hours": 40, "distance": 285, "zone_risk": 0.6, "rating": 4.8, "actual_income": 2000}
    cur = {"deliveries": 100, "hours": 40}
    base = risk_assessment.calculate_personalized_baseline([], cur)
    personal = risk_assessment.calculate_personalized_baseline([dict(week) for _ in range(14)], cur)
    assert np.isfinite(personal) and personal != base


# ── BUG-22: run-now clears the /latest cache ───────────────────────────────
def test_run_now_invalidates_latest_cache(client, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "k")
    main._last_manual_run = 0.0
    main._latest_cache.update(at=9e12, data={"status": "success", "count": 0, "data": []})
    monkeypatch.setattr(trigger_monitor, "run_and_record", lambda: {"inserted": 5, "skipped_zones": []})
    assert client.post("/api/trigger/run-now", headers={"X-Admin-Token": "k"}).status_code == 200
    assert main._latest_cache["data"] is None
    main._last_manual_run = 0.0


# ── BUG-23: racing purchases are not lost ──────────────────────────────────
class RacingSB:
    """First guarded update matches no row (another purchase won), the second succeeds."""
    def __init__(self, first, second):
        self.profiles = [first, second]
        self.reads = 0
        self.updates = 0
        self.current = None

    def table(self, _): return self
    def select(self, *_): return self
    def eq(self, *_): return self
    def is_(self, *_): return self
    def limit(self, *_): return self

    def update(self, d):
        self.pending = d
        return self

    def execute(self):
        r = type("R", (), {})()
        if hasattr(self, "pending"):
            self.updates += 1
            update, self.__dict__["pending"] = self.pending, None
            del self.__dict__["pending"]
            r.data = [] if self.updates == 1 else [{**self.profiles[1], **update}]
        else:
            r.data = [self.profiles[min(self.reads, 1)]]
            self.reads += 1
        return r


def test_enroll_retries_after_losing_a_race(monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "sandbox")
    first = {"avg_weekly_income": 9500, "coverage_days_paid": 7}
    second = {"avg_weekly_income": 9500, "coverage_days_paid": 14}      # someone else bought a week meanwhile
    sb = RacingSB(first, second)
    monkeypatch.setattr(policy, "get_supabase", lambda: sb)
    out = policy.enroll_user("u1", "weekly")
    assert sb.reads == 2 and sb.updates == 2
    assert out["weeks_paid"] == (14 + 7) // 7        # built on the FRESH value, nothing lost


def test_enroll_gives_up_after_repeated_conflicts(monkeypatch):
    monkeypatch.setenv("PAYMENT_MODE", "sandbox")

    class AlwaysLose(RacingSB):
        def execute(self):
            r = type("R", (), {})()
            if hasattr(self, "pending"):
                del self.__dict__["pending"]
                r.data = []
            else:
                r.data = [self.profiles[0]]
            return r

    monkeypatch.setattr(policy, "get_supabase", lambda: AlwaysLose({"avg_weekly_income": 9500}, {}))
    with pytest.raises(policy.EnrollmentConflict):
        policy.enroll_user("u1", "weekly")
