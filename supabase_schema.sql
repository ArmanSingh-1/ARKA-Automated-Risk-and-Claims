-- ============================================================
-- ARKA Supabase Schema
--
-- Run in: Supabase Dashboard → SQL Editor → New query
-- Safe to re-run: every statement is idempotent, so this works
-- on a fresh project and on one that already has tables.
-- Run this file BEFORE demo_data.sql.
-- ============================================================


-- ============================================================
-- profiles — one row per user (linked to auth.users)
-- ============================================================

CREATE TABLE IF NOT EXISTS public.profiles (
  id                      UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  full_name               TEXT NOT NULL,
  email                   TEXT NOT NULL,
  phone                   TEXT,
  city                    TEXT,
  delivery_zone           TEXT,
  platform                TEXT CHECK (platform IN ('zepto','blinkit','swiggy','zomato','dunzo','other')),
  avg_weekly_income       NUMERIC(10,2),
  avg_weekly_hours        NUMERIC(5,1),
  avg_weekly_deliveries   INTEGER,
  upi_id                  TEXT,
  onboarding_complete     BOOLEAN DEFAULT FALSE,
  policy_status           TEXT DEFAULT 'pending'
                          CHECK (policy_status IN ('pending','active','inactive','rejected')),
  -- Policy enrollment
  plan_type               TEXT CHECK (plan_type IN ('daily','weekly','monthly')),
  plan_start_date         TIMESTAMPTZ,
  plan_expires_at         TIMESTAMPTZ,
  plan_premium_inr        NUMERIC(8,2),
  risk_score              NUMERIC(5,2),
  premium_tier            NUMERIC(3,1),          -- 1.0, 2.0 or 3.0 (%)
  weeks_paid              INTEGER DEFAULT 0,
  coverage_days_paid      INTEGER DEFAULT 0,     -- total days of cover bought; weeks_paid = days / 7
  created_at              TIMESTAMPTZ DEFAULT NOW(),
  updated_at              TIMESTAMPTZ DEFAULT NOW()
);

-- Databases created from an older schema file may not have weeks_paid yet
ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS weeks_paid INTEGER DEFAULT 0;
ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS coverage_days_paid INTEGER DEFAULT 0;

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own profile"   ON public.profiles;
DROP POLICY IF EXISTS "Users can insert own profile" ON public.profiles;
DROP POLICY IF EXISTS "Users can update own profile" ON public.profiles;

CREATE POLICY "Users can view own profile"
  ON public.profiles FOR SELECT
  USING (auth.uid() = id);

CREATE POLICY "Users can insert own profile"
  ON public.profiles FOR INSERT
  WITH CHECK (auth.uid() = id);

-- Row policy: a user may only touch their own row ...
CREATE POLICY "Users can update own profile"
  ON public.profiles FOR UPDATE
  USING (auth.uid() = id)
  WITH CHECK (auth.uid() = id);

-- ... and COLUMN privileges decide WHICH columns the browser may write.
-- Policy / pricing / risk columns (policy_status, plan_*, risk_score,
-- premium_tier, weeks_paid, coverage_days_paid) are deliberately NOT granted: they
-- are written only by the backend (service-role key) via POST /api/policy/enroll.
-- avg_weekly_income is NOT granted either: premiums are a percentage of it, so a
-- user must not be able to edit it after sign-up. It is self-declared once at
-- registration (the handle_new_user trigger below copies it from the sign-up
-- metadata, running as SECURITY DEFINER, so no client grant is needed) and can only
-- be corrected by the backend / staff.
-- Table-level grants must be revoked first, otherwise they would still apply.
REVOKE INSERT, UPDATE ON public.profiles FROM anon, authenticated;

GRANT INSERT (id, full_name, email, phone, city, delivery_zone, platform,
              avg_weekly_hours, avg_weekly_deliveries,
              upi_id, onboarding_complete)
  ON public.profiles TO authenticated;

GRANT UPDATE (full_name, phone, city, delivery_zone, platform,
              avg_weekly_hours, avg_weekly_deliveries,
              upi_id, onboarding_complete)
  ON public.profiles TO authenticated;

-- Keep updated_at current on every update
CREATE OR REPLACE FUNCTION public.handle_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS set_updated_at ON public.profiles;

CREATE TRIGGER set_updated_at
  BEFORE UPDATE ON public.profiles
  FOR EACH ROW EXECUTE FUNCTION public.handle_updated_at();


-- ============================================================
-- New-user trigger — creates a profiles row when someone signs up
--
-- The register form passes its fields as sign-up metadata
-- (raw_user_meta_data), so this works whether or not email
-- confirmation is on, and even if the user confirms on another
-- device. It never blocks sign-up: if the full insert fails
-- (e.g. a bad value), a minimal profile row is created instead.
-- ============================================================

CREATE OR REPLACE FUNCTION public.safe_numeric(txt TEXT)
RETURNS NUMERIC
LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
  RETURN NULLIF(txt, '')::NUMERIC;
EXCEPTION WHEN others THEN
  RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  meta JSONB := COALESCE(NEW.raw_user_meta_data, '{}'::JSONB);
  plat TEXT  := lower(NULLIF(meta->>'platform', ''));
  name TEXT  := COALESCE(NULLIF(meta->>'full_name', ''), NULLIF(split_part(COALESCE(NEW.email, ''), '@', 1), ''), 'New user');
BEGIN
  BEGIN
    INSERT INTO public.profiles (
      id, full_name, email, phone, city, delivery_zone, platform,
      avg_weekly_income, avg_weekly_hours, upi_id, onboarding_complete
    ) VALUES (
      NEW.id,
      name,
      COALESCE(NEW.email, ''),
      NULLIF(meta->>'phone', ''),
      NULLIF(meta->>'city', ''),
      NULLIF(meta->>'delivery_zone', ''),
      CASE WHEN plat IN ('zepto','blinkit','swiggy','zomato','dunzo','other') THEN plat END,
      public.safe_numeric(meta->>'avg_weekly_income'),
      public.safe_numeric(meta->>'avg_weekly_hours'),
      NULLIF(meta->>'upi_id', ''),
      NULLIF(meta->>'delivery_zone', '') IS NOT NULL
    )
    ON CONFLICT (id) DO NOTHING;
  EXCEPTION WHEN others THEN
    INSERT INTO public.profiles (id, full_name, email)
    VALUES (NEW.id, name, COALESCE(NEW.email, ''))
    ON CONFLICT (id) DO NOTHING;
  END;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;

CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();


-- ============================================================
-- claims — one row per parametric trigger event for a user
-- Read by ClaimsPage. Users see only their own claims.
-- Backend writes with the service-role key (bypasses RLS).
-- ============================================================

CREATE TABLE IF NOT EXISTS public.claims (
  id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  trigger_type     TEXT NOT NULL,
  zone             TEXT NOT NULL,
  disruption_level TEXT CHECK (disruption_level IN ('Red','Orange','Yellow')),
  payout_amount    NUMERIC(10,2) DEFAULT 0,
  premium_at_claim NUMERIC(8,2),
  status           TEXT DEFAULT 'processing'
                   CHECK (status IN ('processing','under_review','auto_approved','paid_out','rejected')),
  fraud_score      INTEGER,
  notes            TEXT,
  is_mock          BOOLEAN DEFAULT FALSE,      -- true for seeded demo rows
  paid_at          TIMESTAMPTZ,
  created_at       TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_claims_user_created
  ON public.claims (user_id, created_at DESC);

ALTER TABLE public.claims ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own claims" ON public.claims;

CREATE POLICY "Users can view own claims"
  ON public.claims FOR SELECT
  USING (auth.uid() = user_id);


-- ============================================================
-- claim_appeals — a user's appeal against a rejected claim
-- Written from ClaimsPage; one appeal per claim.
-- ============================================================

CREATE TABLE IF NOT EXISTS public.claim_appeals (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  claim_id   UUID NOT NULL UNIQUE REFERENCES public.claims(id) ON DELETE CASCADE,
  user_id    UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
  message    TEXT NOT NULL CHECK (char_length(btrim(message)) BETWEEN 10 AND 2000),
  status     TEXT NOT NULL DEFAULT 'submitted'
             CHECK (status IN ('submitted','in_review','upheld','overturned')),
  created_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE public.claim_appeals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view own appeals"   ON public.claim_appeals;
DROP POLICY IF EXISTS "Users can appeal own rejected claims" ON public.claim_appeals;

CREATE POLICY "Users can view own appeals"
  ON public.claim_appeals FOR SELECT
  USING (auth.uid() = user_id);

-- Only the claim's owner, and only while the claim is rejected.
CREATE POLICY "Users can appeal own rejected claims"
  ON public.claim_appeals FOR INSERT
  WITH CHECK (
    auth.uid() = user_id
    AND EXISTS (
      SELECT 1 FROM public.claims c
      WHERE c.id = claim_id AND c.user_id = auth.uid() AND c.status = 'rejected'
    )
  );

-- Status changes are made by ARKA staff / the backend, never by the user.
REVOKE INSERT, UPDATE, DELETE ON public.claim_appeals FROM anon, authenticated;
GRANT SELECT ON public.claim_appeals TO authenticated;
GRANT INSERT (claim_id, user_id, message) ON public.claim_appeals TO authenticated;


-- ============================================================
-- trigger_data — live API snapshots per zone
-- Populated every 10 min by the backend APScheduler job.
--
-- Column names are plain lowercase on purpose: the backend inserts
-- currentspeed, freeflowspeed, ... (see trigger_monitor.py).
-- ============================================================

CREATE TABLE IF NOT EXISTS public.trigger_data (
  id                    BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
  zone_id               TEXT NOT NULL,
  temperature_c         DOUBLE PRECISION,
  feels_like_c          DOUBLE PRECISION,
  heat_index_c          DOUBLE PRECISION,
  wind_speed            DOUBLE PRECISION,
  rainfall_mm           DOUBLE PRECISION,
  humidity_pct          DOUBLE PRECISION,
  visibility            DOUBLE PRECISION,
  aqi_index             INTEGER,
  currentspeed          INTEGER,
  freeflowspeed         INTEGER,
  currenttraveltime     INTEGER,
  freeflowtraveltime    INTEGER,
  roadclosure           BOOLEAN,
  timestamp             TIMESTAMPTZ NOT NULL,
  created_at            TIMESTAMPTZ DEFAULT TIMEZONE('utc'::TEXT, NOW()) NOT NULL
);

-- Which window rainfall_mm covers: 3 (a 3-hour total) or 1 (a 1-hour total, a lower
-- bound of the 3-hour value). NULL when the provider reported no precipitation.
ALTER TABLE public.trigger_data ADD COLUMN IF NOT EXISTS rainfall_window_h SMALLINT;

-- Databases created from an earlier version of this file may have
-- camelCase columns. Rename them so inserts from the backend work.
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns
             WHERE table_schema = 'public' AND table_name = 'trigger_data'
               AND column_name = 'currentSpeed') THEN
    ALTER TABLE public.trigger_data RENAME COLUMN "currentSpeed"        TO currentspeed;
    ALTER TABLE public.trigger_data RENAME COLUMN "freeFlowSpeed"       TO freeflowspeed;
    ALTER TABLE public.trigger_data RENAME COLUMN "currentTravelTime"   TO currenttraveltime;
    ALTER TABLE public.trigger_data RENAME COLUMN "freeFlowTravelTime"  TO freeflowtraveltime;
    ALTER TABLE public.trigger_data RENAME COLUMN "roadClosure"         TO roadclosure;
  END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_trigger_data_zone_time
  ON public.trigger_data (zone_id, timestamp DESC);

ALTER TABLE public.trigger_data ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow authenticated users to read trigger data" ON public.trigger_data;

-- Backend inserts use the service-role key (bypasses RLS).
-- Signed-in users may read the data, e.g. for dashboards.
CREATE POLICY "Allow authenticated users to read trigger data"
  ON public.trigger_data FOR SELECT
  TO authenticated
  USING (TRUE);
