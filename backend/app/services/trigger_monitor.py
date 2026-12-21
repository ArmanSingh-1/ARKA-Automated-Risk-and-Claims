import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler

from app.db.supabase_client import get_supabase
from app.services.api_clients.weather_client import fetch_weather_data
from app.services.api_clients.aqi_client import fetch_aqi_data
from app.services.api_clients.traffic_client import fetch_traffic_data

logger = logging.getLogger(__name__)

# ─── Delivery zones to monitor ───────────────────────────────────────────────
ZONES_TO_MONITOR = [
    {"zone_id": "vadodara_sayajigunj", "lat": 22.3100, "lon": 73.1750},
    {"zone_id": "vadodara_waghodia",   "lat": 22.2886, "lon": 73.3639},
    {"zone_id": "vadodara_alkapuri",   "lat": 22.3081, "lon": 73.1666},
    {"zone_id": "vadodara_makarpura",  "lat": 22.2597, "lon": 73.1979},
    {"zone_id": "vadodara_gotri",      "lat": 22.3147, "lon": 73.1492},
]

# Result of the most recent run, exposed through /health.
last_run: dict = {"at": None, "ok": None, "inserted": 0, "error": None}

# Only one monitoring cycle may run at a time (scheduler vs. manual trigger).
_job_lock = threading.Lock()


class TriggerMonitorError(RuntimeError):
    """Raised when a monitoring cycle could not store its readings."""


class CycleAlreadyRunning(TriggerMonitorError):
    """Another monitoring cycle (scheduler or manual) is still in progress."""


def _build_record(zone: dict, now_utc: str) -> Optional[dict]:
    """
    Fetch all three providers for one zone and build a trigger_data row.

    Missing readings are stored as NULL — never as 0 — so a provider outage can
    not masquerade as "0 °C / 0 km/h / AQI 0". Returns None when every provider
    came back empty (nothing worth storing for this zone).
    """
    weather = fetch_weather_data(zone["lat"], zone["lon"])
    aqi     = fetch_aqi_data(zone["lat"], zone["lon"])
    traffic = fetch_traffic_data(zone["lat"], zone["lon"])

    if not (weather or aqi or traffic):
        logger.warning("No provider data for zone %s — skipping.", zone["zone_id"])
        return None

    return {
        "zone_id":            zone["zone_id"],
        "temperature_c":      weather.get("temperature_c"),
        "feels_like_c":       weather.get("feels_like_c"),
        "heat_index_c":       weather.get("heat_index_c"),
        "wind_speed":         weather.get("wind_speed"),
        "rainfall_mm":        weather.get("rainfall_mm"),
        "rainfall_window_h":  weather.get("rainfall_window_h"),
        "humidity_pct":       weather.get("humidity_pct"),
        "visibility":         weather.get("visibility"),
        "aqi_index":          aqi.get("aqi_index"),
        "currentspeed":       traffic.get("currentSpeed"),
        "freeflowspeed":      traffic.get("freeFlowSpeed"),
        "currenttraveltime":  traffic.get("currentTravelTime"),
        "freeflowtraveltime": traffic.get("freeFlowTravelTime"),
        "roadclosure":        traffic.get("roadClosure"),
        "timestamp":          now_utc,
    }


def trigger_monitoring_job() -> dict:
    """
    Runs one monitoring cycle: fetch weather, AQI and traffic for every zone and
    write the readings to Supabase (trigger_data) with the service-role key.

    Returns {"inserted": n, "skipped_zones": [...]}.
    Raises TriggerMonitorError when nothing could be stored, so callers (and the
    /api/trigger/run-now endpoint) never report success for a failed cycle.
    """
    if not _job_lock.acquire(blocking=False):
        raise CycleAlreadyRunning("A monitoring cycle is already running.")

    try:
        logger.info("Starting trigger monitoring cycle...")
        supabase = get_supabase()
        now_utc = datetime.now(timezone.utc).isoformat()

        # Zones are independent, so fetch them in parallel. With per-request
        # timeouts the whole cycle is bounded even if a provider hangs.
        with ThreadPoolExecutor(max_workers=len(ZONES_TO_MONITOR)) as pool:
            built = list(pool.map(lambda z: _build_record(z, now_utc), ZONES_TO_MONITOR))

        records = [r for r in built if r is not None]
        skipped = [z["zone_id"] for z, r in zip(ZONES_TO_MONITOR, built) if r is None]

        if not records:
            raise TriggerMonitorError(
                "No data provider returned readings. "
                "Check WEATHER_API_KEY / AQI_API_KEY / TRAFFIC_API_KEY."
            )

        try:
            try:
                response = supabase.table("trigger_data").insert(records).execute()
            except Exception as e:
                # Database not migrated yet (column added in supabase_schema.sql)?
                # Keep collecting data without it rather than failing every cycle.
                if "rainfall_window_h" not in str(e):
                    raise
                logger.warning("trigger_data.rainfall_window_h is missing — re-run supabase_schema.sql. "
                               "Storing readings without it for now.")
                legacy = [{k: v for k, v in r.items() if k != "rainfall_window_h"} for r in records]
                response = supabase.table("trigger_data").insert(legacy).execute()
        except Exception as e:
            raise TriggerMonitorError(f"Failed to insert trigger records: {type(e).__name__}") from e

        inserted = len(response.data or [])
        if inserted == 0:
            raise TriggerMonitorError("Supabase insert returned no rows.")
        logger.info("Inserted %d trigger records (skipped zones: %s).", inserted, skipped or "none")

        _prune_old_records(supabase)
        return {"inserted": inserted, "skipped_zones": skipped}
    finally:
        _job_lock.release()


def _prune_old_records(supabase) -> None:
    """Delete trigger_data rows older than 14 days. Never fails the cycle."""
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
        resp = supabase.table("trigger_data").delete().lt("timestamp", cutoff).execute()
        if resp.data:
            logger.info("Purged %d expired trigger records (older than 14 days).", len(resp.data))
    except Exception as e:
        logger.warning("Could not prune old trigger records: %s", type(e).__name__)


def run_and_record() -> dict:
    """Run one cycle and remember the outcome for /health. Re-raises on failure."""
    try:
        result = trigger_monitoring_job()
    except CycleAlreadyRunning:
        # Another cycle owns the lock and will record its own outcome. Do not
        # overwrite the last real result shown by /health with "already running".
        raise
    except Exception as e:
        last_run.update(at=datetime.now(timezone.utc).isoformat(), ok=False, inserted=0, error=str(e))
        raise
    last_run.update(at=datetime.now(timezone.utc).isoformat(), ok=True, inserted=result["inserted"], error=None)
    return result


def _scheduled_job() -> None:
    """Scheduler entry point: log failures instead of letting them bubble up."""
    try:
        run_and_record()
    except Exception as e:
        logger.error("Scheduled trigger monitoring failed: %s", e)


# ─── Scheduler bootstrap ─────────────────────────────────────────────────────
def start_trigger_monitor_scheduler() -> BackgroundScheduler:
    """
    Initializes APScheduler to run the monitoring cycle every 10 minutes.
    Call once from the FastAPI lifespan.
    """
    scheduler = BackgroundScheduler()
    scheduler.add_job(
        _scheduled_job, "interval", minutes=10,
        max_instances=1, coalesce=True, id="trigger_monitoring_job",
    )
    scheduler.start()
    logger.info("APScheduler started: trigger monitoring runs every 10 minutes.")
    return scheduler


if __name__ == "__main__":
    import sys
    import time
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    logger.info("Running trigger_monitor.py directly for testing...")

    # Run once immediately so you can verify the insert in Supabase right away
    run_and_record()

    sched = start_trigger_monitor_scheduler()
    try:
        while True:
            time.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        sched.shutdown()
        logger.info("Scheduler shut down cleanly.")
