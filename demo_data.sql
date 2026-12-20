-- ============================================================
-- ARKA Demo Data
--
-- Run in: Supabase Dashboard → SQL Editor → New query
--
-- Prerequisites:
--   1. supabase_schema.sql has been run.
--   2. The two demo users exist in Authentication → Users
--      (demo.arjun@arka.in and demo.priya@arka.in).
--
-- Safe to re-run: profiles are upserted and Arjun's demo
-- claims are replaced each time, so nothing is duplicated.
-- Passwords are NOT stored in this file.
-- ============================================================

DO $$
DECLARE
  arjun_id UUID := '97ce8207-5d2a-4683-b52e-41fe6a754712';
  priya_id UUID := '115f9441-5d10-4ce2-9d0d-f5598a112df8';
BEGIN

  -- ==========================================================
  -- DEMO USER 1: Arjun Sharma
  -- 12 weeks paid, active policy, 3 claims in different states
  -- ==========================================================

  INSERT INTO public.profiles (
    id, full_name, email, phone, city, delivery_zone, platform,
    avg_weekly_income, avg_weekly_hours, avg_weekly_deliveries,
    upi_id, onboarding_complete, policy_status,
    plan_type, plan_start_date, plan_expires_at, plan_premium_inr,
    risk_score, premium_tier, weeks_paid, coverage_days_paid, created_at, updated_at
  ) VALUES (
    arjun_id,
    'Arjun Sharma',
    'demo.arjun@arka.in',
    '9876543210',
    'Vadodara',
    'vadodara_waghodia',
    'zepto',
    9500.00,
    52,
    130,
    'arjun.sharma@upi',
    TRUE,
    'active',
    'weekly',
    NOW() - INTERVAL '84 days',   -- started 12 weeks ago
    NOW() + INTERVAL '7 days',    -- expires next week
    95.00,
    35,           -- matches risk_scoring.py (income >= 7000)
    1,            -- chose the 1 % tier: 1 % of 9,500 = 95
    12,
    84,           -- 12 weeks of cover bought
    NOW() - INTERVAL '84 days',
    NOW()
  )
  ON CONFLICT (id) DO UPDATE SET
    full_name             = EXCLUDED.full_name,
    email                 = EXCLUDED.email,
    phone                 = EXCLUDED.phone,
    city                  = EXCLUDED.city,
    delivery_zone         = EXCLUDED.delivery_zone,
    platform              = EXCLUDED.platform,
    avg_weekly_income     = EXCLUDED.avg_weekly_income,
    avg_weekly_hours      = EXCLUDED.avg_weekly_hours,
    avg_weekly_deliveries = EXCLUDED.avg_weekly_deliveries,
    upi_id                = EXCLUDED.upi_id,
    onboarding_complete   = EXCLUDED.onboarding_complete,
    policy_status         = EXCLUDED.policy_status,
    plan_type             = EXCLUDED.plan_type,
    plan_start_date       = EXCLUDED.plan_start_date,
    plan_expires_at       = EXCLUDED.plan_expires_at,
    plan_premium_inr      = EXCLUDED.plan_premium_inr,
    risk_score            = EXCLUDED.risk_score,
    premium_tier          = EXCLUDED.premium_tier,
    weeks_paid            = EXCLUDED.weeks_paid,
    coverage_days_paid    = EXCLUDED.coverage_days_paid,
    updated_at            = NOW();

  -- ==========================================================
  -- DEMO USER 2: Priya Patel
  -- 3 weeks paid, active policy, no claims yet
  -- ==========================================================

  INSERT INTO public.profiles (
    id, full_name, email, phone, city, delivery_zone, platform,
    avg_weekly_income, avg_weekly_hours, avg_weekly_deliveries,
    upi_id, onboarding_complete, policy_status,
    plan_type, plan_start_date, plan_expires_at, plan_premium_inr,
    risk_score, premium_tier, weeks_paid, coverage_days_paid, created_at, updated_at
  ) VALUES (
    priya_id,
    'Priya Patel',
    'demo.priya@arka.in',
    '9123456789',
    'Vadodara',
    'vadodara_sayajigunj',
    'blinkit',
    7200.00,
    40,
    90,
    'priya.patel@upi',
    TRUE,
    'active',
    'weekly',
    NOW() - INTERVAL '21 days',   -- started 3 weeks ago
    NOW() + INTERVAL '4 days',
    144.00,
    35,           -- matches risk_scoring.py (income >= 7000)
    2,            -- chose the 2 % tier: 2 % of 7,200 = 144
    3,
    21,           -- 3 weeks of cover bought
    NOW() - INTERVAL '21 days',
    NOW()
  )
  ON CONFLICT (id) DO UPDATE SET
    full_name             = EXCLUDED.full_name,
    email                 = EXCLUDED.email,
    phone                 = EXCLUDED.phone,
    city                  = EXCLUDED.city,
    delivery_zone         = EXCLUDED.delivery_zone,
    platform              = EXCLUDED.platform,
    avg_weekly_income     = EXCLUDED.avg_weekly_income,
    avg_weekly_hours      = EXCLUDED.avg_weekly_hours,
    avg_weekly_deliveries = EXCLUDED.avg_weekly_deliveries,
    upi_id                = EXCLUDED.upi_id,
    onboarding_complete   = EXCLUDED.onboarding_complete,
    policy_status         = EXCLUDED.policy_status,
    plan_type             = EXCLUDED.plan_type,
    plan_start_date       = EXCLUDED.plan_start_date,
    plan_expires_at       = EXCLUDED.plan_expires_at,
    plan_premium_inr      = EXCLUDED.plan_premium_inr,
    risk_score            = EXCLUDED.risk_score,
    premium_tier          = EXCLUDED.premium_tier,
    weeks_paid            = EXCLUDED.weeks_paid,
    coverage_days_paid    = EXCLUDED.coverage_days_paid,
    updated_at            = NOW();

  -- ==========================================================
  -- CLAIMS for Arjun — replaced on every run
  -- ==========================================================

  DELETE FROM public.claims WHERE user_id = arjun_id AND is_mock = TRUE;

  -- Claim 1: Paid out — heavy rainfall, 7 weeks ago
  INSERT INTO public.claims (
    user_id, trigger_type, zone, disruption_level,
    payout_amount, premium_at_claim, status, fraud_score,
    notes, is_mock, paid_at, created_at
  ) VALUES (
    arjun_id,
    'heavy_rainfall',
    'Waghodia',
    'Red',
    1900.00,
    95.00,
    'paid_out',
    9,
    'Rainfall recorded at 67mm in 3 hours across Waghodia zone on 2025-08-14. Trigger threshold: 15mm/3hrs. All 6 fraud layers passed. Payout credited within 3h 42m.',
    TRUE,
    NOW() - INTERVAL '49 days' + INTERVAL '4 hours',
    NOW() - INTERVAL '49 days'
  );

  -- Claim 2: Auto-approved — severe AQI, 3 weeks ago
  INSERT INTO public.claims (
    user_id, trigger_type, zone, disruption_level,
    payout_amount, premium_at_claim, status, fraud_score,
    notes, is_mock, paid_at, created_at
  ) VALUES (
    arjun_id,
    'severe_aqi',
    'Waghodia',
    'Orange',
    950.00,
    95.00,
    'auto_approved',
    11,
    'AQI index sustained at 318 for 5 hours in Waghodia zone. Threshold: AQI > 300 for 3+ hours. Orange disruption level — 50% payout rate applied.',
    TRUE,
    NOW() - INTERVAL '21 days' + INTERVAL '2 hours',
    NOW() - INTERVAL '21 days'
  );

  -- Claim 3: Under review — extreme heat, 2 days ago
  INSERT INTO public.claims (
    user_id, trigger_type, zone, disruption_level,
    payout_amount, premium_at_claim, status, fraud_score,
    notes, is_mock, paid_at, created_at
  ) VALUES (
    arjun_id,
    'extreme_heat',
    'Waghodia',
    'Orange',
    950.00,
    95.00,
    'under_review',
    22,
    'Temperature reached 44.1°C with humidity at 43% at 1:15 PM. Trigger conditions met (>43°C + humidity >40%). Fraud validation running — location cross-check pending.',
    TRUE,
    NULL,
    NOW() - INTERVAL '2 days'
  );

END $$;