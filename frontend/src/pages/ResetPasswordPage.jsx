import React, { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { supabase } from '../lib/supabase'
import { Lock, Eye, EyeOff, AlertCircle, CheckCircle2, ArrowRight } from 'lucide-react'

const MIN_LEN = 8

/**
 * Landing page of the "Forgot password?" email link.
 * Supabase puts a recovery session in the URL; detectSessionInUrl (see
 * lib/supabase.js) turns it into a session, after which updateUser() may set a
 * new password.
 */
export default function ResetPasswordPage() {
  const navigate = useNavigate()
  const [status, setStatus]     = useState('checking')   // checking | ready | invalid
  const [password, setPassword] = useState('')
  const [confirm, setConfirm]   = useState('')
  const [showPass, setShowPass] = useState(false)
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState('')

  useEffect(() => {
    let cancelled = false
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, session) => {
      if (session && (event === 'PASSWORD_RECOVERY' || event === 'SIGNED_IN')) setStatus('ready')
    })

    supabase.auth.getSession()
      .then(({ data: { session } }) => { if (!cancelled && session) setStatus('ready') })
      .catch(() => {})

    // No recovery session shortly after load => the link is expired or was already used.
    const timer = setTimeout(() => setStatus((s) => (s === 'checking' ? 'invalid' : s)), 4000)

    return () => { cancelled = true; clearTimeout(timer); subscription.unsubscribe() }
  }, [])

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (password.length < MIN_LEN) { setError(`Password must be at least ${MIN_LEN} characters.`); return }
    if (password !== confirm)      { setError('Passwords do not match.'); return }

    setLoading(true)
    try {
      const { error: updateError } = await supabase.auth.updateUser({ password })
      if (updateError) throw updateError
      await supabase.auth.signOut()
      navigate('/login', { replace: true, state: { notice: 'Password updated. Sign in with your new password.' } })
    } catch (err) {
      setError(err.message || 'Could not update the password. Please request a new link.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-shell">
      <div className="auth-shell-bg" />
      <div className="auth-shell-overlay" />

      <div className="auth-content">
        <header className="auth-header">
          <div className="arka-logo">
            <img src="/logo-dark.webp" alt="ARKA Logo" className="arka-logo-img" />
          </div>
          <div className="auth-headline">
            <h1>Set a new password</h1>
            <p>Choose a new password for your ARKA account.</p>
          </div>
        </header>

        {status === 'checking' && (
          <div className="auth-card" style={{ alignItems: 'center' }}>
            <div className="loading-spinner" />
          </div>
        )}

        {status === 'invalid' && (
          <div className="auth-card">
            <div className="alert alert-error" role="alert">
              <AlertCircle size={15} />
              <span>This reset link is invalid or has expired. Request a new one from the sign-in page.</span>
            </div>
            <Link to="/login" className="btn-primary" style={{ textAlign: 'center', textDecoration: 'none' }}>
              Back to sign in <ArrowRight size={16} />
            </Link>
          </div>
        )}

        {status === 'ready' && (
          <form className="auth-card" onSubmit={handleSubmit} noValidate>
            {error && (
              <div className="alert alert-error" role="alert">
                <AlertCircle size={15} /><span>{error}</span>
              </div>
            )}

            <div className="field-group">
              <label className="field-label" htmlFor="new-password">New password</label>
              <div className="field-wrapper">
                <span className="field-icon"><Lock size={16} /></span>
                <input
                  id="new-password"
                  type={showPass ? 'text' : 'password'}
                  autoComplete="new-password"
                  className="field-input has-suffix"
                  placeholder={`At least ${MIN_LEN} characters`}
                  value={password}
                  onChange={(e) => { setPassword(e.target.value); setError('') }}
                  disabled={loading}
                />
                <button
                  type="button" className="field-suffix-btn"
                  onClick={() => setShowPass((v) => !v)}
                  aria-label={showPass ? 'Hide password' : 'Show password'}
                >
                  {showPass ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>

            <div className="field-group">
              <label className="field-label" htmlFor="confirm-password">Confirm password</label>
              <div className="field-wrapper">
                <span className="field-icon"><Lock size={16} /></span>
                <input
                  id="confirm-password"
                  type={showPass ? 'text' : 'password'}
                  autoComplete="new-password"
                  className="field-input"
                  placeholder="Repeat the new password"
                  value={confirm}
                  onChange={(e) => { setConfirm(e.target.value); setError('') }}
                  disabled={loading}
                />
              </div>
            </div>

            <button type="submit" className="btn-primary" disabled={loading}>
              {loading
                ? <><span className="btn-spinner" /> Updating...</>
                : <>Update password <CheckCircle2 size={16} /></>}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}
