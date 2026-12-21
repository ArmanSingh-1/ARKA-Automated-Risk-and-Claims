import React, { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { supabase, API_URL, isDemoSession, getDemoProfile } from '../lib/supabase'
import {
  Shield, CheckCircle2, CloudRain, Activity,
  IndianRupee, ChevronRight, RefreshCw, AlertTriangle
} from 'lucide-react'
import AppNav from '../components/AppNav'
import { isPolicyActive, isPolicyExpired, premiumLabel, planName, formatDate } from '../lib/policy'
import { formatZone, cityOfZone } from '../lib/zones'
import { snapshotAlerts } from '../lib/triggers'
import { riskScoreFromIncome, recommendedTier } from '../lib/pricing'

const BACKEND = API_URL

const getRiskColor = s => s <= 35 ? '#22c55e' : s <= 65 ? '#f59e0b' : '#ef4444'
const getRiskLabel = s => s <= 35 ? 'Low Risk' : s <= 65 ? 'Moderate Risk' : 'High Risk'

function RiskGauge({ score }) {
  const color = getRiskColor(score)
  return (
    <div className="risk-gauge-wrap">
      <svg viewBox="0 0 120 70" width="180" height="108" style={{ overflow: 'visible' }}>
        <path d="M10,60 A50,50 0 0,1 110,60" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="8" strokeLinecap="round" pathLength="100" />
        <path d="M10,60 A50,50 0 0,1 110,60" fill="none" stroke={color} strokeWidth="8" strokeLinecap="round"
          pathLength="100" strokeDasharray={`${score} 100`}
          style={{ transition: 'stroke-dasharray 1.2s ease' }} />
        <text x="60" y="54" textAnchor="middle" fontSize="22" fontWeight="800" fill="#fff">{score}</text>
        <text x="60" y="65" textAnchor="middle" fontSize="9" fill="rgba(255,255,255,0.35)">/ 100</text>
      </svg>
      <span className="risk-gauge-label" style={{ color }}>{getRiskLabel(score)}</span>
    </div>
  )
}

export default function DashboardPage() {
  const navigate = useNavigate()
  const [profile, setProfile]   = useState(null)
  const [authUser, setAuthUser] = useState(null)
  const [loading, setLoading]   = useState(true)
  const [riskData, setRiskData] = useState(null)
  const [triggers, setTriggers] = useState([])
  // Tracked separately: the risk endpoint and the zone-data endpoint can fail independently.
  const [riskOk, setRiskOk]   = useState(null)    // null = loading
  const [zonesOk, setZonesOk] = useState(null)
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    const init = async () => {
      // ── Demo mode (only honoured when VITE_DEMO_MODE=true) ──
      if (isDemoSession()) {
        const demoProfile = getDemoProfile()
        setAuthUser({ id: demoProfile.id, email: demoProfile.email })
        setProfile(demoProfile)
        setLoading(false)
        return
      }

      // ── PRODUCTION: real Supabase session ──
      try {
        const { data: { user } } = await supabase.auth.getUser()
        if (user) {
          setAuthUser(user)
          const { data } = await supabase.from('profiles').select('*').eq('id', user.id).single()
          setProfile(data)
        }
      } catch (err) {
        console.error('[ARKA] could not load profile:', err)
      }
      setLoading(false)
    }
    init()
  }, [])

  useEffect(() => {
    if (!profile) return   // wait until profile is loaded

    // fetch() only rejects on network errors; HTTP 4xx/5xx still resolve, so
    // check `ok` explicitly. The badge says "Live" only if the API really answered.
    const getJson = async (url, init) => {
      const res = await fetch(url, init)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      return res.json()
    }

    const fetchBackend = async () => {
      setRiskOk(null)
      setZonesOk(null)
      const [risk, zones] = await Promise.allSettled([
        getJson(`${BACKEND}/api/risk/predict-user`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            deliveries:    profile.avg_weekly_deliveries ?? 80,
            hours:         profile.avg_weekly_hours      ?? 40,
            weekly_income: profile.avg_weekly_income     ?? null,
            platform:      profile.platform              ?? 'other',
            zone:          profile.delivery_zone         ?? '',
          }),
        }),
        getJson(`${BACKEND}/api/trigger/latest`),
      ])

      const riskGood  = risk.status === 'fulfilled' && risk.value?.status === 'success'
      const zonesGood = zones.status === 'fulfilled' && zones.value?.status === 'success' && Array.isArray(zones.value.data)
      setRiskData(riskGood ? risk.value : null)
      setTriggers(zonesGood ? zones.value.data.slice(0, 8) : [])
      setRiskOk(riskGood)
      setZonesOk(zonesGood)
    }
    fetchBackend()
  }, [profile, refreshKey])   // re-run when profile loads or on manual refresh

  if (loading) return <div className="app-loading"><div className="loading-spinner" /></div>

  const active      = isPolicyActive(profile)
  const expired     = isPolicyExpired(profile)
  const name        = profile?.full_name?.split(' ')[0] || authUser?.email?.split('@')[0] || 'Partner'
  // Use the backend risk score; offline, fall back to the SAME income formula the backend
  // uses (lib/pricing.js mirrors backend/app/services/risk_scoring.py), so the two agree.
  const profileIncome = Number(profile?.avg_weekly_income) || 0
  const riskScore   = riskData?.risk_score
    ?? (profileIncome > 0 ? riskScoreFromIncome(profileIncome) : null)
  const weeklyIncome = riskData?.predicted_weekly_income_inr ?? profile?.avg_weekly_income ?? null
  const premiumTier  = riskData?.premium_tier ?? (profileIncome > 0 ? recommendedTier(profileIncome) : null)
  const expiry    = profile?.plan_expires_at ? new Date(profile.plan_expires_at) : null
  const daysLeft  = expiry ? Math.max(0, Math.ceil((expiry - new Date()) / 86400000)) : null
  const weeksPaid = profile?.weeks_paid ?? 0

  return (
    <div className="dash-shell">
      <AppNav profile={profile} />

      <div className="dash-body">

        {/* ── PAGE HEADER ── */}
        <div className="dash-page-hd">
          <div>
            <h1 className="dash-h1">Welcome back, {name}</h1>
            <p className="dash-h1-sub">
              {active
                ? `Coverage active · expires ${formatDate(profile.plan_expires_at)}`
                : expired
                  ? `Your plan expired on ${formatDate(profile.plan_expires_at)}. Renew to restore automatic income protection.`
                  : 'No active policy. Set up a plan to enable automatic income protection.'}
            </p>
          </div>
          <span className={`dash-status-pill ${active ? 'pill-active' : 'pill-pending'}`}>
            {active ? <CheckCircle2 size={12} /> : <Shield size={12} />}
            {active ? 'Policy Active' : expired ? 'Policy Expired' : 'No Coverage'}
          </span>
        </div>

        {/* ── MAIN GRID ── */}
        <div className="dash-main-grid">

          {/* LEFT COLUMN */}
          <div className="dash-col-left">

            {/* Policy card */}
            <div className="dash-card">
              <div className="dash-card-hd">
                <Shield size={14} className="dash-card-icon" />
                <span className="dash-card-title">Policy Status</span>
                <span className={`dash-chip ${active ? 'chip-green' : 'chip-amber'}`}>
                  {active ? 'Active' : expired ? 'Expired' : 'Inactive'}
                </span>
              </div>
              <div className="dash-card-bd">
                {active ? (
                  <>
                    {[
                      ['Plan type',     planName(profile.plan_type)],
                      [premiumLabel(profile.plan_type), `₹${Number(profile.plan_premium_inr).toLocaleString('en-IN')}`],
                      ['Expires',        `${formatDate(profile.plan_expires_at, { day: 'numeric', month: 'short' })} · ${daysLeft}d remaining`],
                      ['UPI ID',         profile.upi_id || '—'],
                    ].map(([l, v]) => (
                      <div key={l} className="dash-row">
                        <span className="dash-row-l">{l}</span>
                        <span className="dash-row-v" style={l === 'Expires' && daysLeft != null && daysLeft < 3 ? { color: '#ef4444' } : {}}>{v}</span>
                      </div>
                    ))}
                    <button className="dash-link-btn" onClick={() => navigate('/policy')}>
                      Manage Plan <ChevronRight size={13} />
                    </button>
                  </>
                ) : (
                  <>
                    <p className="dash-card-empty-text">
                      {expired ? 'Your plan has expired. Renew your plan' : 'No active coverage. Activate a plan'} to protect your income from weather disruptions, AQI events, and traffic lockdowns.
                    </p>
                    <button className="dash-primary-btn" onClick={() => navigate('/policy')}>
                      {expired ? 'Renew My Policy' : 'Set Up My Policy'} <ChevronRight size={13} />
                    </button>
                  </>
                )}
              </div>
            </div>

            {/* Eligibility tracker */}
            <div className="dash-card">
              <div className="dash-card-hd">
                <Activity size={14} className="dash-card-icon" />
                <span className="dash-card-title">Claim Eligibility</span>
                <span className="dash-chip chip-muted">{weeksPaid}/12 weeks</span>
              </div>
              <div className="dash-card-bd">
                <div className="dash-elig-bar-wrap">
                  <div className="dash-elig-bar">
                    <div className="dash-elig-fill" style={{ width: `${Math.min(100, (weeksPaid / 12) * 100)}%` }} />
                  </div>
                  <div className="dash-elig-labels">
                    <span>Week {weeksPaid}</span>
                    <span>Week 12 — eligible</span>
                  </div>
                </div>
                <p className="dash-card-empty-text" style={{ marginTop: 10 }}>
                  {weeksPaid >= 12
                    ? 'You are claim-eligible. ARKA will auto-initiate payouts when a trigger fires in your zone.'
                    : `${12 - weeksPaid} more premium weeks until claim eligibility. Premiums continue after the 12-week mark.`}
                </p>
                <button className="dash-link-btn" onClick={() => navigate('/claims')}>
                  View Claims History <ChevronRight size={13} />
                </button>
              </div>
            </div>

          </div>

          {/* RIGHT COLUMN */}
          <div className="dash-col-right">

            {/* Risk Score */}
            <div className="dash-card">
              <div className="dash-card-hd">
                <Activity size={14} className="dash-card-icon" />
                <span className="dash-card-title">ML Risk Score</span>
                <span className="dash-live-badge">
                  <span className={`live-dot-sm ${riskOk === false ? 'live-dot-off' : ''}`} />
                  {riskOk === null ? 'Loading' : riskOk ? 'Live' : 'Offline'}
                </span>
              </div>
              <div className="dash-card-bd dash-center">
                {riskOk === null && (
                  <div className="dash-loading-state">
                    <div className="loading-spinner" />
                    <span>Calculating risk score...</span>
                  </div>
                )}
                {riskOk === false && riskScore === null && (
                  <div className="dash-offline-state">
                    <AlertTriangle size={24} color="rgba(255,255,255,0.2)" />
                    <p>{zonesOk === false ? 'Backend offline. Start the FastAPI server to see live risk scores.' : 'The risk model is unavailable right now. Please try again shortly.'}</p>
                  </div>
                )}
                {riskOk !== null && riskScore !== null && (
                  <>
                    <RiskGauge score={riskScore} />
                    <div style={{ width: '100%', marginTop: 12 }}>
                      {weeklyIncome != null && (
                        <div className="dash-row">
                          <span className="dash-row-l">Predicted weekly income</span>
                          <span className="dash-row-v">₹{Math.round(Number(weeklyIncome)).toLocaleString('en-IN')}</span>
                        </div>
                      )}
                      {premiumTier && (
                        <div className="dash-row">
                          <span className="dash-row-l">Recommended premium tier</span>
                          <span className="dash-row-v" style={{ color: premiumTier === 1 ? '#22c55e' : premiumTier === 2 ? '#f59e0b' : '#ef4444' }}>
                            {premiumTier}% of weekly income
                          </span>
                        </div>
                      )}
                    </div>
                    <p className="dash-risk-note">
                      {!riskData && 'Live model unavailable — showing an estimate from your profile income. '}
                      Your risk score is calculated from your average weekly income: lower income means less financial buffer, so a higher score.
                      Higher score = higher risk = higher recommended premium tier. The predicted income above comes from the ARKA model.
                    </p>
                  </>
                )}
              </div>
            </div>

            {/* Profile summary */}
            <div className="dash-card">
              <div className="dash-card-hd">
                <IndianRupee size={14} className="dash-card-icon" />
                <span className="dash-card-title">Profile Summary</span>
              </div>
              <div className="dash-card-bd">
                {[
                  ['Full name',    profile?.full_name   || '—'],
                  ['Platform',     profile?.platform    || '—'],
                  ['City',         profile?.city        || '—'],
                  ['Zone',         formatZone(profile?.delivery_zone)],
                  ['Weekly hrs',   profile?.avg_weekly_hours != null ? `${profile.avg_weekly_hours} hrs` : '—'],
                  ['Weekly income',profile?.avg_weekly_income != null ? `₹${Number(profile.avg_weekly_income).toLocaleString('en-IN')}` : '—'],
                ].map(([l, v]) => (
                  <div key={l} className="dash-row">
                    <span className="dash-row-l">{l}</span>
                    <span className="dash-row-v" style={{ textTransform: l === 'Platform' ? 'capitalize' : 'none' }}>{v}</span>
                  </div>
                ))}
              </div>
            </div>

          </div>
        </div>

        {/* ── LIVE ZONE CONDITIONS ── */}
        <div className="dash-card" style={{ marginTop: 16 }}>
          <div className="dash-card-hd">
            <CloudRain size={14} className="dash-card-icon" />
            <span className="dash-card-title">Live Zone Conditions{cityOfZone(triggers[0]?.zone_id) ? ` — ${cityOfZone(triggers[0].zone_id)}` : ''}</span>
            <span className="dash-live-badge">
              <span className={`live-dot-sm ${zonesOk === false ? 'live-dot-off' : ''}`} />
              Updated every 10 min
            </span>
            <button className="dash-icon-btn" onClick={() => setRefreshKey(k => k + 1)} title="Refresh">
              <RefreshCw size={12} />
            </button>
          </div>

          {zonesOk === null && (
            <div className="dash-table-placeholder">Loading zone data...</div>
          )}
          {zonesOk === false && (
            <div className="dash-table-placeholder">Live zone data is unavailable right now. Try Refresh in a moment.</div>
          )}
          {zonesOk === true && triggers.length === 0 && (
            <div className="dash-table-placeholder">No data yet. Monitoring runs every 10 minutes.</div>
          )}
          {zonesOk === true && triggers.length > 0 && (
            <div className="dash-zone-table">
              <div className="dzt-head">
                <div>Zone</div>
                <div>Temperature</div>
                <div>Rainfall</div>
                <div>AQI</div>
                <div>Traffic Speed</div>
                <div>Status</div>
              </div>
              {triggers.map((row, i) => {
                const { rain: rainAlert, heat: tempAlert, aqi: aqiAlert, road: roadAlert, jam: jamAlert, any: alert } = snapshotAlerts(row)
                return (
                  <div key={i} className={`dzt-row ${alert ? 'dzt-alert' : ''}`}>
                    <div className="dzt-zone">
                      <span className={`dzt-dot ${alert ? 'dzt-dot-red' : 'dzt-dot-green'}`} />
                      {formatZone(row.zone_id)}
                    </div>
                    <div className={tempAlert ? 'dzt-val alert-val' : 'dzt-val'}>
                      {row.temperature_c != null ? `${row.temperature_c}°C` : '—'}
                    </div>
                    <div className={rainAlert ? 'dzt-val alert-val' : 'dzt-val'}>
                      {row.rainfall_mm != null ? `${row.rainfall_mm} mm${row.rainfall_window_h ? ` / ${row.rainfall_window_h}h` : ''}` : '—'}
                    </div>
                    <div className={aqiAlert ? 'dzt-val alert-val' : 'dzt-val'}>
                      {row.aqi_index ?? '—'}
                    </div>
                    <div className={jamAlert || roadAlert ? 'dzt-val alert-val' : 'dzt-val'}>
                      {roadAlert ? 'Road closed' : row.currentspeed != null ? `${row.currentspeed} km/h` : '—'}
                    </div>
                    <div>
                      {alert
                        ? <span className="dzt-badge dzt-badge-alert">Threshold Reached</span>
                        : <span className="dzt-badge dzt-badge-ok">Normal</span>}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>

        <p className="dash-footer-note">
          ARKA · Automated Risk and Claims Assistant · v1.0 · IRDAI Parametric Sandbox
        </p>
      </div>
    </div>
  )
}
