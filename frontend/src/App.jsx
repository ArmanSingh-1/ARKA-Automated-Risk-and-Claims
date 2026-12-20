import React, { useEffect, useState } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { supabase, DEMO_MODE, getDemoProfile } from './lib/supabase'
import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import DashboardPage from './pages/DashboardPage'
import PolicyEnrollmentPage from './pages/PolicyEnrollmentPage'
import EmailVerificationPage from './pages/EmailVerificationPage'
import LandingPage from './pages/LandingPage'
import ClaimsPage from './pages/ClaimsPage'
import ResetPasswordPage from './pages/ResetPasswordPage'
import PWAInstallPrompt from './components/PWAInstallPrompt'

export default function App() {
  const [session, setSession] = useState(undefined)

  useEffect(() => {
    // ── Demo mode: a local-only session kept in localStorage ──
    // Only honoured when VITE_DEMO_MODE=true. Otherwise stale demo keys are
    // cleared so they can never shadow a real Supabase session.
    if (DEMO_MODE && localStorage.getItem('arka_demo_user') === 'true') {
      const profile = getDemoProfile()
      setSession({ user: { id: profile.id || 'demo', email: profile.email || 'demo@arka.app' }, demo: true })
      return
    }
    if (!DEMO_MODE) {
      localStorage.removeItem('arka_demo_user')
      localStorage.removeItem('arka_demo_profile')
    }

    // ── Real Supabase session ──
    // If Supabase is unreachable or throws, fall back to "signed out" instead of
    // leaving the user on the loading spinner forever.
    supabase.auth.getSession()
      .then(({ data: { session } }) => setSession(session))
      .catch((err) => {
        console.error('[ARKA] getSession failed:', err)
        setSession(null)
      })

    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setSession(session)
    })

    return () => subscription.unsubscribe()
  }, [])

  if (session === undefined) {
    return (
      <div className="app-loading">
        <div className="loading-spinner" />
      </div>
    )
  }

  return (
    <BrowserRouter>
      <PWAInstallPrompt />
      <Routes>
        <Route path="/"             element={!session ? <LandingPage />       : <Navigate to="/dashboard" replace />} />
        <Route path="/login"        element={!session ? <LoginPage />         : <Navigate to="/dashboard" replace />} />
        <Route path="/register"     element={!session ? <RegisterPage />      : <Navigate to="/dashboard" replace />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/verify-email" element={<EmailVerificationPage />} />
        <Route path="/dashboard"    element={session   ? <DashboardPage />    : <Navigate to="/login"     replace />} />
        <Route path="/policy"       element={session   ? <PolicyEnrollmentPage /> : <Navigate to="/login" replace />} />
        <Route path="/claims"       element={session   ? <ClaimsPage />           : <Navigate to="/login" replace />} />
        <Route path="*"             element={<Navigate to={session ? '/dashboard' : '/'} replace />} />
      </Routes>
    </BrowserRouter>
  )
}
