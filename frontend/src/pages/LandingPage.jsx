import React, { useState, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { API_URL } from '../lib/supabase'
import { TRIGGERS, DATA_SOURCES, snapshotAlerts } from '../lib/triggers'
import { formatZone } from '../lib/zones'
import { weeklyPremium, maxPayout } from '../lib/pricing'
import {
  Shield, ArrowRight, ChevronDown, Activity, CloudRain,
  Thermometer, Wind, AlertTriangle, Waves, Lock, MapPin,
  CheckCircle2, Clock
} from 'lucide-react'

const BACKEND = API_URL

// Case-study arithmetic (illustrative). A normal working day earns 20 % of the
// weekly income; during the rainfall event the rider completed 4 of his usual 22
// deliveries per day, for 4 days. Everything shown derives from these constants.
const DAILY_SHARE    = 0.2
const EVENT_DAYS     = 4
const DELIVERED_RATE = 4 / 22

// Same formulas the enrollment page and the backend use (lib/pricing.js), so the
// ₹ shown here is exactly what the user is later quoted for a weekly plan.
function calcPlan(income, pct) {
  return { premium: weeklyPremium(income, pct), payout: maxPayout(income, pct) }
}

export default function LandingPage() {
  const navigate = useNavigate()
  const [income, setIncome]         = useState(9500)
  const [rawIncome, setRawIncome]   = useState('9500')
  const [zones, setZones]           = useState([])
  const [activeTrigger, setActive]  = useState(0)

  useEffect(() => {
    fetch(`${BACKEND}/api/trigger/latest`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (d?.status === 'success') setZones(d.data?.slice(0, 5) || []) })
      .catch(() => {})
  }, [])

  const tickerItems = zones.length > 0
    ? zones
    : ['sayajigunj', 'waghodia', 'alkapuri', 'makarpura', 'gotri'].map(z => ({ zone_id: `vadodara_${z}`, _placeholder: true }))

  // While the box is empty or 0 the plan cards must not keep quoting the previous income.
  const incomeValid = rawIncome !== '' && rawIncome !== '0'
  const plan1 = calcPlan(income, 1)
  const plan2 = calcPlan(income, 2)
  const plan3 = calcPlan(income, 3)

  // Digits only (no letters, signs or separators) and capped, so what is typed can
  // never drift away from the income the plans are calculated from.
  const handleIncomeChange = (val) => {
    const digits = val.replace(/\D/g, '').slice(0, 5)
    const n = parseInt(digits, 10)
    if (!isNaN(n) && n > 0) {
      const capped = Math.min(n, 50000)
      setIncome(capped)
      setRawIncome(String(capped))
    } else {
      setRawIncome(digits === '' ? '' : '0')   // keep the last valid income until a new one is typed
    }
  }

  const t = TRIGGERS[activeTrigger]
  const normalDay   = Math.round(income * DAILY_SHARE)
  const disruptedDay = Math.round(income * DAILY_SHARE * DELIVERED_RATE)
  // Derived from the two rounded daily figures shown in the text, so the story adds up exactly.
  const lostWeek    = (normalDay - disruptedDay) * EVENT_DAYS

  return (
    <div className="land">

      {/* LIVE TICKER */}
      <div className="land-ticker">
        <span className="land-ticker-label">LIVE</span>
        <div className="land-ticker-track">
          <div className="land-ticker-inner">
            {/* Rendered twice for a seamless loop; the copy is hidden from assistive tech. */}
            {[0, 1].map(pass => tickerItems.map((z, i) => {
              const alert = !z._placeholder && snapshotAlerts(z).any
              const info  = z._placeholder
                ? 'Monitoring active — awaiting next data cycle'
                : `${z.temperature_c ?? '—'}°C · ${z.rainfall_mm ?? '—'}mm rain · AQI ${z.aqi_index ?? '—'}`
              return (
                <span key={`${pass}-${i}`} className={`land-ticker-zone ${alert ? 'ticker-alert' : ''}`} aria-hidden={pass === 1 || undefined}>
                  <span className={`ticker-dot ${alert ? 'dot-red' : 'dot-green'}`} />
                  {formatZone(z.zone_id)} · {info}
                </span>
              )
            }))}
          </div>
        </div>
      </div>

      {/* NAV */}
      <nav className="land-nav">
        <img src="/logo-dark.webp" alt="ARKA" className="land-nav-logo" />
        <div className="land-nav-links">
          <a href="#calculator">Calculator</a>
          <a href="#how">How It Works</a>
          <a href="#coverage">Coverage</a>
          <a href="#scenario">Scenario</a>
        </div>
        <div className="land-nav-actions">
          <button className="land-nav-ghost" onClick={() => navigate('/login')}>Sign In</button>
          <button className="land-nav-cta"   onClick={() => navigate('/register')}>
            Get Protected <ArrowRight size={13} />
          </button>
        </div>
      </nav>

      {/* HERO */}
      <section className="land-hero">
        <div className="land-hero-radial" />

        {/* Left */}
        <div className="land-hero-left">
          <div className="land-badge">
            <Shield size={12} /> Parametric Income Protection · Vadodara Pilot
          </div>
          <h1 className="land-h1">
            Your income,<br />protected by<br />
            <span>data, not paperwork.</span>
          </h1>
          <p className="land-hero-sub">
            ARKA monitors weather, AQI, and traffic in your delivery zone every 10 minutes.
            When a threshold is crossed, your payout fires automatically to your UPI — no claim form, no waiting.
          </p>
          <div className="land-hero-proof">
            <div className="land-proof-item">
              <span className="land-proof-n">&lt; 4 hrs</span>
              <span className="land-proof-l">payout after trigger</span>
            </div>
            <div className="land-proof-div" />
            <div className="land-proof-item">
              <span className="land-proof-n">6-layer</span>
              <span className="land-proof-l">AI fraud pipeline</span>
            </div>
            <div className="land-proof-div" />
            <div className="land-proof-item">
              <span className="land-proof-n">5 triggers</span>
              <span className="land-proof-l">auto-monitored 24/7</span>
            </div>
          </div>
        </div>

        {/* Right — Calculator */}
        <div id="calculator" className="land-hero-right">
          <div className="land-calc">
            <div className="land-calc-hd">
              <Activity size={15} color="#f59e0b" />
              <span>Premium Calculator</span>
              <span className="land-calc-live">
                <span className="live-dot-sm" /> Live
              </span>
            </div>

            <label className="land-calc-label" htmlFor="calc-income">Your average weekly income (₹)</label>
            <div className="land-calc-input-wrap">
              <span className="land-calc-rupee">₹</span>
              <input
                id="calc-income" type="text" inputMode="numeric" autoComplete="off"
                className="land-calc-input"
                value={rawIncome} placeholder="9500"
                onChange={e => handleIncomeChange(e.target.value)}
                onBlur={() => setRawIncome(String(income))}
                aria-describedby="calc-income-hint"
              />
            </div>
            {!incomeValid && (
              <p id="calc-income-hint" role="status" style={{ fontSize: 11, color: '#f59e0b', margin: '-2px 0 8px' }}>
                Enter your weekly income to see your plans.
              </p>
            )}
            <input
              type="range" min={1000} max={30000} step={500} aria-label="Weekly income"

              value={income} className="land-calc-range"
              onChange={e => { setIncome(Number(e.target.value)); setRawIncome(String(e.target.value)) }}
            />
            <div className="land-calc-range-labels"><span>₹1,000</span><span>₹30,000</span></div>

            <div className="land-calc-plans">
              {[
                { pct: '1%', name: 'Basic',         ...plan1 },
                { pct: '2%', name: 'Standard',      ...plan2, popular: true },
                { pct: '3%', name: 'Comprehensive', ...plan3 },
              ].map((p, i) => (
                <div key={i} className={`land-calc-plan ${p.popular ? 'calc-plan-pop' : ''}`}>
                  {p.popular && <div className="land-calc-pop-badge">Popular</div>}
                  <div className="land-calc-plan-pct">{p.pct}</div>
                  <div className="land-calc-plan-name">{p.name}</div>
                  <div className="land-calc-plan-premium">{incomeValid ? `₹${p.premium.toLocaleString('en-IN')}` : '—'}<span>/wk</span></div>
                  <div className="land-calc-plan-arrow">→</div>
                  <div className="land-calc-plan-payout">
                    {incomeValid ? `₹${p.payout.toLocaleString('en-IN')}` : '—'}
                    <span>max payout</span>
                  </div>
                </div>
              ))}
            </div>

            <button className="land-calc-cta" onClick={() => navigate('/register')}>
              Register and Select a Plan <ArrowRight size={14} />
            </button>
            <p className="land-calc-note">Weekly premium = 1%, 2% or 3% of your weekly income; you pick the level when you enrol. Daily and monthly plans are priced pro-rata from it.</p>
          </div>
        </div>
      </section>

      {/* HOW IT WORKS */}
      <section id="how" className="land-section">
        <div className="land-inner land-center">
          <div className="land-label">Parametric Insurance</div>
          <h2 className="land-h2">Three steps.<br />All automated.</h2>

          <div className="land-timeline">
            {[
              { Icon: Activity,     step: 'Monitor',  time: 'Every 10 minutes', desc: 'Weather, AQI, and traffic APIs checked continuously across registered delivery zones.' },
              { Icon: AlertTriangle,step: 'Detect',   time: 'Under 30 seconds', desc: 'Threshold crossed — all eligible partners in the affected zone are identified.' },
              { Icon: CheckCircle2, step: 'Pay',      time: 'Under 4 hours',    desc: 'Claim validated through 6-layer fraud pipeline. Payout credited to UPI. No input needed.' },
            ].map((s, i) => (
              <React.Fragment key={i}>
                <div className="land-tl-step">
                  <s.Icon size={24} color="rgba(255,255,255,0.35)" style={{ marginBottom: 12 }} />
                  <div className="land-tl-time">{s.time}</div>
                  <div className="land-tl-title">{s.step}</div>
                  <div className="land-tl-desc">{s.desc}</div>
                </div>
                {i < 2 && <div className="land-tl-arrow">→</div>}
              </React.Fragment>
            ))}
          </div>
        </div>
      </section>

      {/* SCENARIO */}
      <section id="scenario" className="land-ravi-section">
        <div className="land-inner">
          <div className="land-ravi-example-badge">
            Illustrative scenario — all figures react to your income in the calculator above
          </div>
          <div className="land-ravi-grid">
            <div>
              <div className="land-label" style={{ display: 'block' }}>Case Study</div>
              <h2 className="land-h2">
                ₹{lostWeek.toLocaleString('en-IN')} lost.<br />One week. No recourse.
              </h2>
              <p className="land-ravi-p">
                A Zepto delivery partner in Vadodara averaging <strong>₹{income.toLocaleString('en-IN')}/week</strong>,
                supporting a family of four with no fixed salary and no savings buffer beyond two weeks.
              </p>
              <p className="land-ravi-p">
                During a major rainfall event, 62mm fell in 6 hours. Zepto suppressed orders.
                He completed 4 deliveries instead of 22 — earning ₹{disruptedDay.toLocaleString('en-IN')} instead of
                ₹{normalDay.toLocaleString('en-IN')} per day, for {EVENT_DAYS} days running.
                Weekly income loss: ₹{lostWeek.toLocaleString('en-IN')}.
              </p>
              <div className="land-ravi-callout">
                <div style={{ color: '#ef4444', fontSize: 36, fontWeight: 800, lineHeight: 1 }}>
                  ₹{lostWeek.toLocaleString('en-IN')}
                </div>
                <div style={{ fontSize: 13, color: 'rgba(255,255,255,0.4)', marginTop: 4 }}>
                  lost in one week · over 60% of income · no insurance, no platform support
                </div>
              </div>
            </div>

            <div className="land-ravi-card">
              <div className="land-ravi-card-hd">
                <Shield size={14} color="#22c55e" />
                <span>With ARKA — 1% tier, same scenario</span>
              </div>
              {[
                ['Weekly premium',       `₹${plan1.premium.toLocaleString('en-IN')} (1% of ₹${income.toLocaleString('en-IN')})`],
                ['Trigger detected',     'Rainfall > 15mm in 3 hrs — 11:06 AM'],
                ['Claim auto-initiated', 'No action required — system triggered it'],
                ['Fraud validated',      '6-layer AI pipeline — completed in 8 seconds'],
                ['Payout credited',      `₹${plan1.payout.toLocaleString('en-IN')} to UPI — 3h 42m later`],
              ].map(([l, v]) => (
                <div key={l} className="land-ravi-row">
                  <span className="land-ravi-row-l">{l}</span>
                  <span className="land-ravi-row-v">{v}</span>
                </div>
              ))}
              <div className="land-ravi-notif">
                "Your ARKA claim has been approved. ₹{plan1.payout.toLocaleString('en-IN')} has been transferred to your UPI."
              </div>
              <div className="land-ravi-footnote">
                Figures update automatically when you change your income in the calculator above.
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* TRIGGERS */}
      <section id="coverage" className="land-section land-dark-section">
        <div className="land-inner">
          <div className="land-center">
            <div className="land-label">Coverage</div>
            <h2 className="land-h2">5 parametric triggers.<br />Threshold crossed — payout fired.</h2>
            <p className="land-section-sub">
              Every trigger is a measurable, verifiable data event. No assessor. No ambiguity. No negotiation.
            </p>
          </div>

          <div className="land-triggers-grid">
            {TRIGGERS.map(({ Icon, title, threshold, level, color, pct }, i) => (
              <div
                key={i}
                className={`land-trig-card ${activeTrigger === i ? 'trig-active' : ''}`}
                style={{ '--tc': color }}
                onClick={() => setActive(i)}
              >
                <Icon size={20} color={activeTrigger === i ? color : 'rgba(255,255,255,0.4)'} style={{ marginBottom: 10 }} />
                <div className="land-trig-name">{title}</div>
                <div className="land-trig-thresh">{threshold}</div>
                <div className={`land-trig-level ${level === 'Red' ? 'lv-red' : 'lv-orange'}`}>
                  {level} · {pct}% payout
                </div>
              </div>
            ))}
          </div>

          {/* Selected trigger detail */}
          <div className="land-trigger-card" style={{ borderColor: t.color + '30', background: t.color + '06', marginTop: 16 }}>
            <div className="land-trigger-card-hd">
              <t.Icon size={28} color={t.color} />
              <div style={{ textAlign: 'left' }}>
                <div className="land-trigger-title" style={{ color: t.color }}>{t.title}</div>
                <div className="land-trigger-threshold">Threshold: <strong>{t.threshold}</strong></div>
              </div>
              <div className={`land-trigger-level ${t.level === 'Red' ? 'level-red' : 'level-orange'}`}>
                {t.level} Disruption — {t.pct}% of eligible payout
              </div>
            </div>
            <p className="land-trigger-desc">{t.desc}</p>
            <div className="land-trigger-payouts">
              {[
                ['Red Disruption',    '100% of eligible payout'],
                ['Orange Disruption', '50% of eligible payout'],
                ['Data sources',      DATA_SOURCES],
              ].map(([l, v]) => (
                <div key={l} className="land-trigger-payout-row">
                  <span className="land-trigger-payout-l">{l}</span>
                  <span className="land-trigger-payout-v">{v}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* TRUST STRIP */}
      <div className="land-trust-strip">
        {[
          [Lock,       '6-Layer Fraud Detection',  'GPS verification, duplicate checks, behavioral anomaly scoring — every claim validated in seconds.'],
          [MapPin,     'Zone-Fenced Precision',     'Only disruptions in your registered delivery zone trigger your policy. City-wide events outside your zone do not count.'],
          [Shield,     'Zero-Action Claims',        'No photos, no call center, no paperwork. If the data threshold is crossed, the payout fires automatically.'],
          [CheckCircle2,'IRDAI Parametric Sandbox', 'Operating under India\'s regulator-approved framework for parametric insurance products.'],
        ].map(([Icon, title, desc]) => (
          <div key={title} className="land-trust-item">
            <Icon size={18} color="rgba(255,255,255,0.35)" style={{ flexShrink: 0, marginTop: 2 }} />
            <div className="land-trust-body">
              <div className="land-trust-title">{title}</div>
              <div className="land-trust-desc">{desc}</div>
            </div>
          </div>
        ))}
      </div>

      {/* FINAL CTA */}
      <section className="land-final">
        <div className="land-final-glow" />
        <div className="land-final-inner">
          <h2 className="land-h2 land-center">
            ₹{plan1.premium}/week to protect<br />₹{plan1.payout.toLocaleString('en-IN')} of income.
          </h2>
          <p style={{ fontSize: 15, color: 'rgba(255,255,255,0.4)', textAlign: 'center', marginBottom: 32, maxWidth: 420, margin: '0 auto 32px' }}>
            Based on your ₹{income.toLocaleString('en-IN')}/week income. Enroll in 3 minutes.
          </p>
          <div className="land-final-btns">
            <button className="land-cta-primary" style={{ fontSize: 15, padding: '14px 28px' }} onClick={() => navigate('/register')}>
              Enroll Now <ArrowRight size={16} />
            </button>
            <button className="land-cta-ghost" onClick={() => navigate('/login')}>
              Already enrolled? Sign In
            </button>
          </div>
        </div>
      </section>

      <footer className="land-footer">
        <img src="/logo-dark.webp" alt="ARKA" style={{ height: 20, opacity: 0.4 }} />
        <p>ARKA — Automated Risk and Claims Assistant · by MainQuest</p>
        <p style={{ color: 'rgba(255,255,255,0.2)' }}>Parametric Income Protection · Vadodara Pilot · IRDAI Parametric Sandbox · {new Date().getFullYear()}</p>
      </footer>
    </div>
  )
}
