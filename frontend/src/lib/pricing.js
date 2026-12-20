// ONE pricing model for the whole app (see docs/premium-models.md):
//   weekly premium = tier % of weekly income (tier 1, 2 or 3)
//   max payout     = 20 x weekly premium
//   a plan is only a billing period, priced pro-rata from the weekly premium.
//
// DISPLAY ONLY — the backend (backend/app/services/policy.py) recomputes the
// price with the same formulas and is the authority. Math.round == the backend's
// round-half-up for positive numbers, so the quote always equals the charge.

export const PLAN_DAYS = { daily: 1, weekly: 7, monthly: 30 }
export const TIERS = [1, 2, 3]
export const COVERAGE_MULTIPLE = 20

export const weeklyPremium = (income, tier) =>
  Math.max(1, Math.round((Number(income) * tier) / 100))

export const periodPremium = (income, tier, planId) =>
  Math.max(1, Math.round((weeklyPremium(income, tier) * PLAN_DAYS[planId]) / 7))

export const maxPayout = (income, tier) => weeklyPremium(income, tier) * COVERAGE_MULTIPLE

// Mirror of backend/app/services/risk_scoring.py (recommended tier shown in the UI).
export function riskScoreFromIncome(income) {
  if (income < 3000) return 90
  if (income >= 7000) return 35
  return Math.round(90 - ((income - 3000) / 4000) * 55)
}
export const recommendedTier = (income) => {
  const s = riskScoreFromIncome(Number(income) || 0)
  return s <= 35 ? 1 : s <= 65 ? 2 : 3
}
