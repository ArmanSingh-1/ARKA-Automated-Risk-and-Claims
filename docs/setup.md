# Local Setup

[← Back to README](../README.md)

This guide sets up ARKA on your machine with a Supabase database.

## Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/), which also installs Python 3.12 for you
- Node.js 18 or newer, with npm
- A Supabase account and project (free tier is enough)

## 1. Create the database

1. In the Supabase dashboard, open **SQL Editor → New query**.
2. Paste the contents of `supabase_schema.sql` from the repository root and click **Run**.
3. Create the two demo users under **Authentication → Users → Add user**. Tick **Auto Confirm User** and use strong passwords stored in a password manager.
   - `demo.arjun@arka.in`
   - `demo.priya@arka.in`
4. Copy each user's UUID from the Users table into the two `UUID :=` lines at the top of `demo_data.sql`.
5. Paste the contents of `demo_data.sql` into a new query and click **Run**.

Creating a user in Supabase automatically creates a bare `profiles` row (a database trigger in `supabase_schema.sql` does this). `demo_data.sql` then fills in the full demo profile and claims.

`supabase_schema.sql` is safe to re-run — and **you must re-run it after pulling this update** (it also adds `trigger_data.rainfall_window_h`, which records whether a rainfall reading is a 1-hour or 3-hour total): it locks policy columns (`policy_status`, `plan_*`, `risk_score`, `premium_tier`, `weeks_paid`) so only the backend can change them, and adds the `claim_appeals` table. `demo_data.sql` updates the two demo profiles and replaces Arjun's demo claims on every run, so re-running it doesn't create duplicates.

## 2. Configure environment variables

Copy the example files and fill them in. The real `.env` files are gitignored.

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

| File | Variable | Purpose |
| --- | --- | --- |
| `backend/.env` | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | Backend access to your Supabase project. Accepts the new `sb_secret_...` key or the legacy `service_role` JWT |
| `backend/.env` | `ADMIN_API_KEY` | Protects `POST /api/trigger/run-now` (send as `X-Admin-Token`). Blank = endpoint disabled |
| `backend/.env` | `PAYMENT_MODE` | `sandbox` activates plans without charging (demos/dev). Anything else — the default — refuses activation, because no payment gateway is integrated yet |
| `backend/.env` | `WEATHER_API_KEY`, `AQI_API_KEY`, `TRAFFIC_API_KEY` | Data-provider keys. `/health` shows which are set (`providers_configured`); missing ones are also logged at startup |
| `backend/.env` | `ARKA_AUTO_TRAIN` | `true` (default) trains the ML model on first start if its files are missing |
| `backend/.env` | `ENABLE_SCHEDULER` | `true` (default) runs the 10-minute data collection inside the API process. `false` hands that job to an external cron (see [Deployment](deployment.md)) |
| `backend/.env` | `FRONTEND_URL`, `CORS_ORIGINS` | Browser origins allowed to call the API (`CORS_ORIGINS` is comma-separated) |
| `frontend/.env` | `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | Frontend access to Supabase (anon key only) |
| `frontend/.env` | `VITE_API_URL` | Where the backend runs (default `http://localhost:8000`) |
| `frontend/.env` | `VITE_SITE_URL` | Optional. Address used in email links. Defaults to the current site |
| `frontend/.env` | `VITE_DEMO_MODE` | `false` for real sign-up, `true` for local-only demo accounts |

Find the URL and keys under **Project Settings → API Keys** in Supabase.

> **Keep the service role key secret.** It bypasses all row-level security. Never put it in frontend code or commit it.

## Supabase authentication settings

Real sign-up sends a verification email. In your Supabase project:

1. Under **Authentication → URL Configuration**, set **Site URL** to `http://localhost:5173` and add `http://localhost:5173/**` to **Redirect URLs**. Add your deployed address here as well when you deploy.
2. Supabase's built-in email sender has a low hourly limit. If you see "Too many sign-up emails", either turn off **Confirm email** in the Email provider settings for local testing, or configure a custom SMTP provider.

## 3. Start the backend

From the `backend/` folder:

```bash
uv sync
uv run uvicorn main:app --reload --port 8000
```

`uv sync` creates `backend/.venv` and installs the exact versions in `uv.lock`.

Check `http://localhost:8000/health`: it returns 200 with `"status":"ok"` when the model, database and scheduler are all healthy, and 503 with `"status":"degraded"` otherwise.

To trigger a monitoring cycle by hand (needs `ADMIN_API_KEY`):

```bash
curl -X POST http://localhost:8000/api/trigger/run-now -H "X-Admin-Token: $ADMIN_API_KEY"
```

Run the backend tests with `uv run --group dev pytest`.

**The risk model trains itself on first start** (a few seconds) if `backend/app/ml_artifacts/` is empty. To train it by hand or retrain after changing the data:

```bash
uv run python scripts/train_global_model.py
```

This writes the model files to `backend/app/ml_artifacts/`. That folder is gitignored, so you'll need to run this step on each new machine.

### Managing backend dependencies

- Add a package: `uv add <package>`
- Remove a package: `uv remove <package>`
- After either, refresh the compatibility file:
  `uv export --frozen --no-hashes --no-dev --no-emit-project -o requirements.txt`

`pyproject.toml` and `uv.lock` are the source of truth. `requirements.txt` is generated from them for hosts that still install with pip.

## 4. Start the frontend

From the `frontend/` folder:

```bash
npm install
npm run dev
```

Open `http://localhost:5173` and sign in with a demo account.

## Optional: run everything with Docker

Instead of steps 3 and 4 you can run both services in containers (Supabase stays hosted, so steps 1 and 2 still apply):

```bash
docker compose --env-file frontend/.env up --build
```

- Backend: `http://localhost:8000` (runtime config from `backend/.env`)
- Frontend: `http://localhost:8080`. Add `http://localhost:8080` to `CORS_ORIGINS` in `backend/.env` and to Supabase's Redirect URLs.
- `VITE_*` values are baked into the frontend bundle at build time, which is why they come from `--env-file` and not from a runtime env.

## Troubleshooting

- **Login does nothing or shows a Supabase error.** Check that `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` in `frontend/.env` match the project, and that the anon key is not the service role key.
- **Backend fails with `SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set`.** Check that `backend/.env` exists and that you started `uvicorn` from the `backend/` folder.
- **Dashboard is empty after login.** Check that `demo_data.sql` ran without errors and that the UUIDs match the users in Authentication.

## Known limitations

- **Demo mode.** Setting `VITE_DEMO_MODE=true` makes registration and login local-only: no Supabase account is created and nothing is saved to the database. Leave it `false` to test the real flow.
- **Claims are seeded.** The backend does not create claims yet. The Claims page shows the demo rows from `demo_data.sql`.
