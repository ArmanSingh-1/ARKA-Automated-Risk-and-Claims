// Shared policy helpers so every page agrees on what "active" means.

/** Active = marked active in the DB AND not past its expiry date. */
export function isPolicyActive(profile) {
  if (profile?.policy_status !== 'active') return false
  if (!profile.plan_expires_at) return true
  return new Date(profile.plan_expires_at).getTime() > Date.now()
}

/** Marked active in the DB but the plan period has ended. */
export function isPolicyExpired(profile) {
  return (
    profile?.policy_status === 'active' &&
    !!profile.plan_expires_at &&
    new Date(profile.plan_expires_at).getTime() <= Date.now()
  )
}

export const capitalize = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : '')

/** "Daily premium" / "Weekly premium" / "Monthly premium" (falls back to "Premium"). */
export const premiumLabel = (planType) =>
  planType ? `${capitalize(planType)} premium` : 'Premium'

/** "Weekly plan" etc. */
export const planName = (planType) => (planType ? `${capitalize(planType)} plan` : '—')

export const formatDate = (iso, opts = { day: 'numeric', month: 'short', year: 'numeric' }) =>
  iso ? new Date(iso).toLocaleDateString('en-IN', opts) : '—'
