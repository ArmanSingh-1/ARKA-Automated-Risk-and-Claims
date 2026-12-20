"""
Server-side policy pricing and enrollment.

PRICING MODEL (one model everywhere: percentage-based, see docs/premium-models.md)
  weekly premium = tier % of the rider's weekly income      (tier 1, 2 or 3)
  max payout     = 20 x weekly premium                       (1 % -> 20 % of income, ...)
  A plan is just a billing period: daily = 1/7 of a week, weekly, monthly = 30 days,
  priced pro-rata from the weekly premium.

Policy columns (policy_status, plan_*, risk_score, premium_tier, weeks_paid,
coverage_days_paid) and avg_weekly_income can not be written by the browser —
Postgres column privileges block it (see supabase_schema.sql). Enrollment goes
through this module with the service-role key, so a client can neither choose its
own price/expiry nor change the income the price is computed from.
"""

import logging
import math
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from app.db.supabase_client import get_supabase
from app.services.risk_scoring import assess_income

logger = logging.getLogger(__name__)

PLAN_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}
TIERS = (1, 2, 3)
COVERAGE_MULTIPLE = 20

PUBLIC_COLUMNS = [
    "plan_type", "plan_start_date", "plan_expires_at", "plan_premium_inr",
    "policy_status", "onboarding_complete", "risk_score", "premium_tier",
    "weeks_paid",
]


def _round_half_up(x: float) -> int:
    # Same rounding as JavaScript's Math.round, so the UI quote always equals the charge.
    return int(math.floor(x + 0.5))


def weekly_premium(weekly_income: float, tier: int) -> int:
    return max(1, _round_half_up(weekly_income * tier / 100))


def period_premium(weekly_income: float, tier: int, plan_id: str) -> int:
    return max(1, _round_half_up(weekly_premium(weekly_income, tier) * PLAN_DAYS[plan_id] / 7))


class ProfileNotFound(LookupError):
    pass


class IncomeMissing(ValueError):
    pass


class PaymentRequired(RuntimeError):
    """Payment was attempted but could not be verified (HTTP 402)."""


class PaymentsNotConfigured(RuntimeError):
    """The server has no way to verify payments (HTTP 503)."""


def verify_payment(user_id: str, plan_id: str, amount_inr: int, payment_ref: Optional[str]) -> None:
    """
    Gate in front of every activation. FAILS CLOSED.

    PAYMENT_MODE=sandbox  -> accepts without charging (demos / local development).
    anything else (default) -> payments must be verified by a real provider. No
        gateway is integrated yet, so activation is refused instead of being free.

    To go live, implement the provider check below (UPI mandate / gateway order
    status looked up by `payment_ref`, amount == amount_inr) and raise
    PaymentRequired when it is not paid.
    """
    mode = os.getenv("PAYMENT_MODE", "live").strip().lower()
    if mode == "sandbox":
        logger.warning("PAYMENT_MODE=sandbox: activating %s plan for %s WITHOUT charging ₹%s.",
                       plan_id, user_id, amount_inr)
        return
    raise PaymentsNotConfigured(
        "Payments are not configured on this server, so plans can not be activated yet."
    )


def enroll_user(user_id: str, plan_id: str, tier: Optional[int] = None,
                payment_ref: Optional[str] = None) -> dict:
    sb = get_supabase()
    found = (
        sb.table("profiles")
        .select("avg_weekly_income, plan_start_date, plan_expires_at, policy_status, coverage_days_paid")
        .eq("id", user_id).limit(1).execute()
    )
    if not found.data:
        raise ProfileNotFound(user_id)
    profile = found.data[0]

    income = float(profile.get("avg_weekly_income") or 0)
    assessment = assess_income(income)
    if assessment is None:
        raise IncomeMissing("Your weekly income is missing from your profile, so a premium can not be calculated.")
    tier = tier or assessment["premium_tier"]            # default = the recommended tier
    amount = period_premium(income, tier, plan_id)

    verify_payment(user_id, plan_id, amount, payment_ref)

    now = datetime.now(timezone.utc)
    days = PLAN_DAYS[plan_id]

    # Buying while still covered EXTENDS the policy from its current end date,
    # instead of throwing away the days already paid for.
    expires_at = _parse(profile.get("plan_expires_at"))
    still_active = profile.get("policy_status") == "active" and expires_at is not None and expires_at > now
    start = (_parse(profile.get("plan_start_date")) or now) if still_active else now
    new_expiry = (expires_at if still_active else now) + timedelta(days=days)

    days_paid = int(profile.get("coverage_days_paid") or 0) + days

    update = {
        "plan_type":           plan_id,
        "plan_start_date":     start.isoformat(),
        "plan_expires_at":     new_expiry.isoformat(),
        "plan_premium_inr":    amount,
        "policy_status":       "active",
        "onboarding_complete": True,
        "premium_tier":        tier,
        "risk_score":          assessment["risk_score"],
        "coverage_days_paid":  days_paid,
        "weeks_paid":          days_paid // 7,         # claim eligibility counts full paid weeks
    }
    result = sb.table("profiles").update(update).eq("id", user_id).execute()
    if not result.data:
        raise ProfileNotFound(user_id)
    row = result.data[0]
    return {k: row.get(k) for k in PUBLIC_COLUMNS}


def _parse(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
