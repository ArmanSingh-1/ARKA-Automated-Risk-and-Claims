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

`supabase_schema.sql` is safe to re-run. `demo_data.sql` updates the two demo profiles and replaces Arjun's demo claims on every run, so re-running it doesn't create duplicates.

## 2. Configure environment variables

Both files are gitignored. Create them yourself.

**`backend/.env`**

```
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
WEATHER_API_KEY=
AQI_API_KEY=
TRAFFIC_API_KEY=
FRONTEND_URL=http://localhost:5173
```

**`frontend/.env`**

```
VITE_SUPABASE_URL=https://your-project-ref.supabase.co
VITE_SUPABASE_ANON_KEY=your-anon-key
VITE_API_URL=http://localhost:8000
VITE_DEMO_MODE=false
```

Find the URL and keys under **Project Settings → API Keys** in Supabase.

> **Keep the service role key secret.** It bypasses all row-level security. Never put it in frontend code or commit it.

The weather, AQI, and traffic keys are optional. Without them, those data sources return empty results.

## 3. Start the backend

From the `backend/` folder:

```bash
uv sync
uv run uvicorn main:app --reload --port 8000
```

`uv sync` creates `backend/.venv` and installs the exact versions in `uv.lock`.

Check that `http://localhost:8000/health` responds.

**Optional: train the risk model.** Until this step is done, the backend logs a warning that model files are missing and the risk endpoints won't return predictions:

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

## Troubleshooting

- **Login does nothing or shows a Supabase error.** Check that `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` in `frontend/.env` match the project, and that the anon key is not the service role key.
- **Backend fails with `SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set`.** Check that `backend/.env` exists and that you started `uvicorn` from the `backend/` folder.
- **Dashboard is empty after login.** Check that `demo_data.sql` ran without errors and that the UUIDs match the users in Authentication.

## Known limitations

- **Demo mode.** Setting `VITE_DEMO_MODE=true` adds a demo login that skips Supabase and keeps a fake session in the browser. Leave it `false` when you want to test against the real database.
- **Verification emails point at the hosted site.** The email-verification redirect is hardcoded to the production URL in `frontend/src/lib/supabase.js`. Accounts created through the register page on localhost will be sent to that URL when they click the link. For local work, use the demo accounts you created with **Auto Confirm User**.
- **Claims are seeded.** The backend does not create claims yet. The Claims page shows the demo rows from `demo_data.sql`.
