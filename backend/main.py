"""
ARKA Backend — FastAPI Entry Point
Starts the FastAPI server with:
- CORS middleware (frontend on :5173)
- APScheduler trigger monitor (every 10 min)
- ML artifact loading (auto-trains them on first start if missing)
- Health check + API endpoints

Error handling: endpoints signal failure with real HTTP status codes
(401/422/429/502/503...) instead of "200 + {status: error}".
"""

import logging
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from typing import Literal, Optional

import requests
from dotenv import load_dotenv

load_dotenv()  # Load .env before anything else

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.auth import get_current_user, require_admin
from app.services import risk_assessment
from app.services import trigger_monitor
from app.services.risk_scoring import premium_tier_for, risk_score_from_income

# ─── Logging setup ────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# ─── Scheduler reference (kept alive for app lifetime) ───────────────────────
scheduler = None
ping_thread = None

MANUAL_RUN_COOLDOWN_S = 60
_last_manual_run = 0.0
_manual_run_guard = threading.Lock()

LATEST_CACHE_TTL_S = 30
_latest_cache = {"at": 0.0, "data": None}

HEALTH_DB_TTL_S = 30
_db_health = {"at": 0.0, "ok": False}


def scheduler_enabled() -> bool:
    """
    ENABLE_SCHEDULER=false turns off the in-process 10-minute job. Use it on hosts
    that sleep idle services (free tiers): trigger the cycle from an external cron
    instead by calling POST /api/trigger/run-now every 10 minutes (see docs/deployment.md).
    """
    return os.getenv("ENABLE_SCHEDULER", "true").strip().lower() not in ("0", "false", "no", "off")


def start_ping_scheduler(server_url: str) -> threading.Thread:
    """
    Starts a background thread that pings the server every 3 minutes.
    This keeps the Render instance from spinning down due to inactivity.
    """
    def ping_server():
        while True:
            try:
                time.sleep(180)  # Wait 3 minutes
                requests.get(f"{server_url}/", timeout=5)  # liveness only
                logger.debug("✅ Ping successful — server kept alive.")
            except Exception as e:
                logger.debug("Ping attempt failed (non-critical): %s", type(e).__name__)

    thread = threading.Thread(target=ping_server, daemon=True)
    thread.start()
    logger.info("✅ Ping scheduler started — server will ping itself every 3 minutes.")
    return thread


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    global scheduler, ping_thread

    # 1. ML artifacts (train them once if this is a fresh checkout)
    if risk_assessment.train_if_missing() or risk_assessment.models_loaded():
        logger.info("✅ ML artifacts (SGD model + scaler) ready.")
    else:
        logger.warning("⚠️  ML artifacts missing — risk endpoints will return 503.")

    # 2. Validate Supabase connection
    try:
        from app.db.supabase_client import get_supabase
        test = get_supabase().table("trigger_data").select("id").limit(1).execute()
        _db_health.update(at=time.time(), ok=True)
        logger.info("✅ Supabase connected — trigger_data has rows: %s", bool(test.data))
    except Exception as e:
        logger.error("❌ Supabase connection failed: %s", e)

    # 3. Start the trigger monitor scheduler (unless an external cron drives it)
    if scheduler_enabled():
        scheduler = trigger_monitor.start_trigger_monitor_scheduler()
    else:
        scheduler = None
        logger.info("In-process scheduler disabled (ENABLE_SCHEDULER=false) — "
                    "call POST /api/trigger/run-now from an external cron.")

    # 4. Keep-alive ping — only on Render, which sets RENDER_EXTERNAL_URL.
    server_url = os.getenv("RENDER_EXTERNAL_URL")
    if server_url:
        ping_thread = start_ping_scheduler(server_url)
        logger.info("Keep-alive ping enabled for %s", server_url)
    else:
        logger.info("Keep-alive ping disabled (RENDER_EXTERNAL_URL not set).")

    missing = [k for k in ("WEATHER_API_KEY", "AQI_API_KEY", "TRAFFIC_API_KEY") if not os.getenv(k)]
    if missing:
        logger.warning("Data-provider keys not set: %s — those readings will be empty.", ", ".join(missing))
    if os.getenv("PAYMENT_MODE", "live").strip().lower() != "sandbox":
        logger.warning("PAYMENT_MODE is not 'sandbox' and no payment gateway is integrated — "
                       "POST /api/policy/enroll will refuse to activate plans.")
    if not os.getenv("ADMIN_API_KEY"):
        logger.warning("ADMIN_API_KEY not set — POST /api/trigger/run-now is disabled.")

    yield  # App is running

    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("APScheduler stopped.")


# ─── App init ─────────────────────────────────────────────────────────────────
app = FastAPI(
    title="ARKA — Automated Risk and Claims API",
    description="Parametric insurance backend for Q-Commerce delivery partners.",
    version="0.1.0",
    lifespan=lifespan,
)

# ─── CORS ─────────────────────────────────────────────────────────────────────
def _norm(origin: str) -> str:
    return origin.strip().rstrip("/")   # browsers send origins without a trailing slash


frontend_url = _norm(os.getenv("FRONTEND_URL", "http://localhost:5173"))
render_frontend_url = _norm(os.getenv("RENDER_EXTERNAL_FRONTEND_URL", ""))
extra_origins = [_norm(o) for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
cors_origins = list(dict.fromkeys(      # de-duplicated, order kept
    [
        "http://localhost:5173",   # Vite dev server
        "http://localhost:3000",   # fallback
        "http://127.0.0.1:5173",
        frontend_url,              # FRONTEND_URL
        *([render_frontend_url] if render_frontend_url else []),
        *extra_origins,            # CORS_ORIGINS (comma-separated)
    ]
))

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Admin-Token"],
)


@app.exception_handler(risk_assessment.ModelNotLoadedError)
async def _model_not_loaded(_: Request, exc: risk_assessment.ModelNotLoadedError):
    return JSONResponse(status_code=503, content={"status": "error", "detail": str(exc)})


# ─── Health checks ────────────────────────────────────────────────────────────
@app.get("/", tags=["Health"])
def root():
    """Liveness: the process is up."""
    return {"status": "ok", "message": "ARKA backend is running."}


def _database_ok() -> bool:
    if time.time() - _db_health["at"] > HEALTH_DB_TTL_S:
        try:
            from app.db.supabase_client import get_supabase
            get_supabase().table("trigger_data").select("id").limit(1).execute()
            _db_health["ok"] = True
        except Exception:
            _db_health["ok"] = False
        _db_health["at"] = time.time()
    return _db_health["ok"]


@app.get("/health", tags=["Health"])
def health():
    """
    Readiness: 200 only when everything the API depends on is working,
    otherwise 503 with status "degraded" and the failing components.
    """
    checks = {
        "ml_model_loaded":   risk_assessment.global_model is not None,
        "ml_scaler_loaded":  risk_assessment.global_scaler is not None,
        "database":          _database_ok(),
        # With an external cron there is no in-process scheduler to wait for.
        "scheduler_running": bool(scheduler and scheduler.running) if scheduler_enabled() else True,
    }
    healthy = all(checks.values())
    body = {
        "status": "ok" if healthy else "degraded",
        **checks,
        "scheduler_mode": "internal" if scheduler_enabled() else "external-cron",
        # Informational (never affects status): which data-provider keys are set.
        "providers_configured": {
            "weather": bool(os.getenv("WEATHER_API_KEY")),
            "aqi":     bool(os.getenv("AQI_API_KEY")),
            "traffic": bool(os.getenv("TRAFFIC_API_KEY")),
        },
        "last_trigger_run": trigger_monitor.last_run,
    }
    return JSONResponse(status_code=200 if healthy else 503, content=body)


# ─── Trigger monitor ──────────────────────────────────────────────────────────
def _stamp_manual_run() -> None:
    global _last_manual_run
    with _manual_run_guard:
        _last_manual_run = time.time()


@app.post("/api/trigger/run-now", tags=["Trigger Monitor"], dependencies=[Depends(require_admin)])
def run_trigger_now():
    """
    Manually fire one monitoring cycle (fetch weather/AQI/traffic, save to Supabase).
    Admin only (X-Admin-Token header) and rate-limited to protect provider quotas.
    """
    global _last_manual_run
    with _manual_run_guard:
        wait = MANUAL_RUN_COOLDOWN_S - (time.time() - _last_manual_run)
    if wait > 0:
        raise HTTPException(
            status_code=429,
            detail=f"Please wait {int(wait) + 1}s before running again.",
            headers={"Retry-After": str(int(wait) + 1)},
        )

    # The cooldown protects provider quotas, so it starts once providers were
    # actually called (success OR a provider failure). Rejections that never reached
    # them (server not configured, a cycle already running) don't lock the admin out.
    try:
        result = trigger_monitor.run_and_record()
    except trigger_monitor.CycleAlreadyRunning as e:
        raise HTTPException(status_code=409, detail=str(e))
    except EnvironmentError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except trigger_monitor.TriggerMonitorError as e:
        _stamp_manual_run()
        raise HTTPException(status_code=502, detail=str(e))
    _stamp_manual_run()
    _latest_cache.update(at=0.0, data=None)      # the next /api/trigger/latest must show the new readings
    return {"status": "success", **result}


@app.get("/api/trigger/latest", tags=["Trigger Monitor"])
def get_latest_trigger_data():
    """Returns ONE latest trigger_data record per zone from Supabase (deduplicated)."""
    now = time.time()
    if _latest_cache["data"] is not None and now - _latest_cache["at"] < LATEST_CACHE_TTL_S:
        return _latest_cache["data"]

    from app.db.supabase_client import get_supabase
    try:
        result = (
            get_supabase().table("trigger_data")
            .select("*").order("timestamp", desc=True).limit(50).execute()
        )
    except Exception:
        logger.exception("Could not read trigger_data")
        raise HTTPException(status_code=503, detail="Live zone data is temporarily unavailable.")

    seen, deduped = set(), []
    for row in (result.data or []):          # newest first -> keep first row per zone
        zid = row.get("zone_id")
        if zid and zid not in seen:
            seen.add(zid)
            deduped.append(row)

    payload = {"status": "success", "count": len(deduped), "data": deduped}
    _latest_cache.update(at=now, data=payload)
    return payload


# ─── Risk assessment ──────────────────────────────────────────────────────────
@app.get("/api/risk/predict-demo", tags=["Risk Assessment"])
def predict_demo():
    """Demo endpoint — predicts weekly income for a sample delivery worker."""
    sample_features = {
        "deliveries": 110, "hours": 42, "distance": 110 * 2.85,
        "zone_risk": 0.65, "rating": 4.85,
    }
    predicted = risk_assessment.calculate_personalized_baseline(
        user_history=[], current_week_features=sample_features,
    )
    return {
        "status": "success",
        "input_features": sample_features,
        "predicted_weekly_income_inr": round(predicted, 2),
    }


class PredictUserRequest(BaseModel):
    """Body of POST /api/risk/predict-user. Every field is optional; null = use default."""
    model_config = ConfigDict(extra="ignore")

    deliveries:    Optional[float] = Field(default=None, ge=0, le=2000)
    hours:         Optional[float] = Field(default=None, ge=0, le=168)   # hours in a week
    weekly_income: Optional[float] = Field(default=None, ge=0, le=10_000_000)
    platform:      Optional[str]   = Field(default=None, max_length=40)
    zone:          Optional[str]   = Field(default=None, max_length=80)   # accepted for compatibility; the score is income-based

    @field_validator("deliveries", "hours", "weekly_income", mode="before")
    @classmethod
    def _no_booleans(cls, v):
        # JSON true/false would otherwise be coerced to 1.0 / 0.0.
        if isinstance(v, bool):
            raise ValueError("must be a number, not a boolean")
        return v


PLATFORM_RISK = {
    "zepto": 0.70, "blinkit": 0.65, "swiggy": 0.55,
    "zomato": 0.50, "dunzo": 0.60, "other": 0.60,
}


@app.post("/api/risk/predict-user", tags=["Risk Assessment"])
def predict_user(data: PredictUserRequest):
    """
    Real user risk assessment endpoint.
    Accepts: { deliveries, hours, weekly_income, platform, zone } (all optional)
    Returns: risk_score (0-100), predicted_weekly_income_inr, premium_tier (1/2/3)

    How the numbers are produced:
      * predicted_weekly_income_inr comes from the ML model using deliveries, hours and platform.
      * risk_score is INCOME-BASED (see risk_scoring.py): it uses `weekly_income` when given,
        otherwise the model's prediction. `zone` is accepted but does not change the score.
    """
    platform = (data.platform or "other").strip().lower()
    zone_risk = PLATFORM_RISK.get(platform, 0.60)

    # `is None` (not truthiness): an explicit 0 is a real value, only null/missing means "use default".
    deliveries = int(round(data.deliveries)) if data.deliveries is not None else 80
    hours = data.hours if data.hours is not None else 40.0

    features = {
        "deliveries": deliveries,
        "hours":      hours,
        "distance":   risk_assessment.estimate_distance_km(deliveries),
        "zone_risk":  zone_risk,
        # rating omitted on purpose -> the model's training mean is used
    }
    predicted = risk_assessment.calculate_personalized_baseline(
        user_history=[], current_week_features=features,
    )

    # Risk score: higher income = lower risk. Falls back to the prediction.
    weekly_income = data.weekly_income if data.weekly_income is not None else predicted
    risk_score = risk_score_from_income(weekly_income)
    return {
        "status": "success",
        "risk_score": risk_score,
        "predicted_weekly_income_inr": round(predicted, 2),
        "premium_tier": premium_tier_for(risk_score),
    }


# ─── Policy enrollment ────────────────────────────────────────────────────────
class EnrollRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: Literal["daily", "weekly", "monthly"]
    premium_tier: Optional[Literal[1, 2, 3]] = None   # % of weekly income; default = recommended tier
    payment_ref: Optional[str] = Field(default=None, max_length=200)   # provider reference once payments are live

    @field_validator("premium_tier", mode="before")
    @classmethod
    def _tier_not_boolean(cls, v):
        if isinstance(v, bool):
            raise ValueError("premium_tier must be 1, 2 or 3")
        return v


@app.post("/api/policy/enroll", tags=["Policy"])
def enroll_policy(body: EnrollRequest, user=Depends(get_current_user)):
    """
    Activate (or change) the signed-in user's plan.
    Price and expiry are decided here, server-side; the browser can no longer
    write policy columns directly (see supabase_schema.sql).
    """
    from app.services import policy
    try:
        profile = policy.enroll_user(str(user.id), body.plan_id, body.premium_tier, body.payment_ref)
    except policy.ProfileNotFound:
        raise HTTPException(status_code=404, detail="Profile not found. Please log out and register again.")
    except policy.IncomeMissing as e:
        raise HTTPException(status_code=400, detail=str(e))
    except policy.PaymentRequired as e:
        raise HTTPException(status_code=402, detail=str(e))
    except policy.PaymentsNotConfigured as e:
        raise HTTPException(status_code=503, detail=str(e))
    except policy.EnrollmentConflict as e:
        raise HTTPException(status_code=409, detail=str(e))
    except EnvironmentError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception:
        logger.exception("Enrollment failed for user %s", user.id)
        raise HTTPException(status_code=500, detail="Enrollment failed. Please try again.")
    return {"status": "success", "profile": profile}
