"""
Rule-based risk score and premium tier.

Kept free of ML / database imports so it is cheap to test and can be shared by
the /api/risk/predict-user and /api/policy/enroll endpoints.
"""

from typing import Optional

# Tier boundaries mirror the fraud-score bands in the docs:
#   0–35 low · 36–65 moderate · 66–100 high
LOW_RISK_MAX = 35
MODERATE_RISK_MAX = 65


def risk_score_from_income(weekly_income: float) -> int:
    """
    Higher weekly income = lower financial vulnerability = lower risk.

      below ₹3,000     -> 90 (very high risk)
      ₹3,000 – ₹7,000  -> linear 90 -> 35
      ₹7,000 and above -> 35 (manageable risk)
    """
    if weekly_income < 3000:
        score = 90
    elif weekly_income >= 7000:
        score = 35
    else:
        score = round(90 - ((weekly_income - 3000) / 4000) * 55)
    return min(100, max(0, int(score)))


def premium_tier_for(risk_score: float) -> int:
    """1 = 1 % of weekly income (low risk), 2 = 2 % (moderate), 3 = 3 % (high)."""
    if risk_score <= LOW_RISK_MAX:
        return 1
    if risk_score <= MODERATE_RISK_MAX:
        return 2
    return 3


def assess_income(weekly_income: Optional[float]) -> Optional[dict]:
    """Convenience wrapper returning {risk_score, premium_tier} or None."""
    if not weekly_income or weekly_income <= 0:
        return None
    score = risk_score_from_income(weekly_income)
    return {"risk_score": score, "premium_tier": premium_tier_for(score)}
