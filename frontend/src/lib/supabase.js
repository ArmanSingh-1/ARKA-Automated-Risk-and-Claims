import { createClient } from '@supabase/supabase-js'

// ─────────────────────────────────────────────────────────────────────────────
// Supabase credentials (from .env)
// ─────────────────────────────────────────────────────────────────────────────
const SUPABASE_URL = import.meta.env.VITE_SUPABASE_URL || 'https://your-project.supabase.co'
const SUPABASE_ANON_KEY = import.meta.env.VITE_SUPABASE_ANON_KEY || 'your-anon-key'
export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'

// Address used inside email links (verification, password reset). Defaults to
// the site the user is on, so it works locally and on any host. Set
// VITE_SITE_URL only if the public address differs from the browser's.
export const SITE_URL =
  import.meta.env.VITE_SITE_URL ||
  (typeof window !== 'undefined' ? window.location.origin : '')

if (!import.meta.env.VITE_SUPABASE_URL || !import.meta.env.VITE_SUPABASE_ANON_KEY) {
  console.warn('[ARKA] VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY are not set. Copy frontend/.env.example to frontend/.env.')
}

export const supabase = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
  auth: {
    autoRefreshToken: true,
    persistSession: true,
    detectSessionInUrl: true,
  },
})

// ─────────────────────────────────────────────────────────────────────────────
// DEMO MODE — bypasses all Supabase auth so no emails are sent.
// Set VITE_DEMO_MODE=true in .env to enable.
// ─────────────────────────────────────────────────────────────────────────────
export const DEMO_MODE = import.meta.env.VITE_DEMO_MODE === 'true'

/**
 * In demo mode, store the full profile locally and mark the user as
 * "signed in" without touching Supabase auth at all.
 * Returns { data, error } shape identical to supabase.auth.signUp().
 */
export function mockDemoSignup(formData) {
  const fakeUserId = 'demo-' + Math.random().toString(36).slice(2)
  const demoUser = {
    id: fakeUserId,
    email: formData.email,
    full_name: formData.full_name,
    phone: formData.phone,
    city: formData.city,
    delivery_zone: formData.delivery_zone,
    platform: formData.platform,
    avg_weekly_income: formData.avg_weekly_income,
    avg_weekly_hours: formData.avg_weekly_hours,
    upi_id: formData.upi_id,
    onboarding_complete: true,
    created_at: new Date().toISOString(),
  }
  // Persist demo user so dashboard can read it
  localStorage.setItem('arka_demo_user', 'true')
  localStorage.setItem('arka_demo_profile', JSON.stringify(demoUser))
  return { data: { user: { id: fakeUserId } }, error: null }
}

// ─────────────────────────────────────────────────────────────────────────────
// Demo-session helpers. EVERY page must go through these instead of reading
// localStorage directly, so demo state is only ever honoured when
// VITE_DEMO_MODE=true (a stale `arka_demo_user` key can never act as a login).
// ─────────────────────────────────────────────────────────────────────────────
export const isDemoSession = () =>
  DEMO_MODE && localStorage.getItem('arka_demo_user') === 'true'

export function getDemoProfile() {
  try {
    return JSON.parse(localStorage.getItem('arka_demo_profile') || '{}') || {}
  } catch {
    return {}
  }
}

export function saveDemoProfile(profile) {
  localStorage.setItem('arka_demo_profile', JSON.stringify(profile))
}

export function clearDemoSession() {
  localStorage.removeItem('arka_demo_user')
  localStorage.removeItem('arka_demo_profile')
}

/** Sign out of whichever kind of session is active (demo and/or Supabase). */
export async function signOutEverywhere() {
  const wasDemo = isDemoSession()
  // Always drop demo leftovers: a stale demo key must never survive a sign-out.
  clearDemoSession()
  if (wasDemo) {
    window.location.href = '/'
    return
  }
  try {
    await supabase.auth.signOut()
  } catch (err) {
    console.error('[ARKA] signOut failed, clearing the local session instead:', err)
    try { await supabase.auth.signOut({ scope: 'local' }) } catch { /* nothing more to do */ }
  }
}

/** Current Supabase access token (for calling the ARKA backend), or null. */
export async function getAccessToken() {
  const { data } = await supabase.auth.getSession()
  return data?.session?.access_token ?? null
}
