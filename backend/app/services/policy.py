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


ENROLL_MAX_ATTEMPTS = 4


class EnrollmentConflict(RuntimeError):
    """Concurrent purchases kept changing the profile; the caller may simply retry (HTTP 409)."""


def enroll_user(user_id: str, plan_id: str, tier: Optional[int] = None,
                payment_ref: Optional[str] = None) -> dict:
    """
    Activate or extend a plan.

    The profile is read, the new expiry/days are computed, and the write is guarded by
    the value of coverage_days_paid that was read (compare-and-set). If two purchases
    race, the loser's update matches no row, so it re-reads and recomputes instead of
    silently overwriting the other purchase. Payment is verified once, not per attempt.
    """
    sb = get_supabase()
    payment_verified = False

    for _ in range(ENROLL_MAX_ATTEMPTS):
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
        chosen_tier = tier or assessment["premium_tier"]        # default = the recommended tier
        amount = period_premium(income, chosen_tier, plan_id)

        if not payment_verified:
            verify_payment(user_id, plan_id, amount, payment_ref)
            payment_verified = True

        now = datetime.now(timezone.utc)
        days = PLAN_DAYS[plan_id]

        # Buying while still covered EXTENDS the policy from its current end date,
        # instead of throwing away the days already paid for.
        expires_at = _parse(profile.get("plan_expires_at"))
        still_active = profile.get("policy_status") == "active" and expires_at is not None and expires_at > now
        start = (_parse(profile.get("plan_start_date")) or now) if still_active else now
        new_expiry = (expires_at if still_active else now) + timedelta(days=days)

        previous_days = profile.get("coverage_days_paid")
        days_paid = int(previous_days or 0) + days

        update = {
            "plan_type":           plan_id,
            "plan_start_date":     start.isoformat(),
            "plan_expires_at":     new_expiry.isoformat(),
            "plan_premium_inr":    amount,
            "policy_status":       "active",
            "onboarding_complete": True,
            "premium_tier":        chosen_tier,
            "risk_score":          assessment["risk_score"],
            "coverage_days_paid":  days_paid,
            "weeks_paid":          days_paid // 7,         # claim eligibility counts full paid weeks
        }

        query = sb.table("profiles").update(update).eq("id", user_id)
        # Guard: only write if nobody changed coverage_days_paid since we read it.
        query = query.is_("coverage_days_paid", "null") if previous_days is None \
            else query.eq("coverage_days_paid", previous_days)
        result = query.execute()
        if result.data:
            row = result.data[0]
            return {k: row.get(k) for k in PUBLIC_COLUMNS}
        logger.info("Enrollment for %s raced with another purchase; retrying.", user_id)

    raise EnrollmentConflict("Another purchase is being processed for this account. Please try again.")


def _parse(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
