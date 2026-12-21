# Deployment

[← Back to README](../README.md)

ARKA deploys as three pieces. Nothing here needs a server you manage.

```md
Browser ──► Frontend (static PWA: Vercel / Netlify / Cloudflare Pages, or the nginx image)
   │                       │
   │  Supabase JS (auth,   │  fetch(VITE_API_URL)
   │  RLS-protected reads) ▼
   └──────────────► Supabase (Postgres + Auth) ◄──── Backend (Docker: FastAPI + scheduler)
                                                         ▲
                                       weather / AQI / traffic APIs
```

## Container images

| Image | Build context | Notes |
| --- | --- | --- |
| `backend/Dockerfile` | `./backend` | Multi-stage. Installs the exact `uv.lock` versions, **trains the ML model at build time** (cold starts never train), runs as a non-root user, one uvicorn worker, honours `$PORT` |
| `frontend/Dockerfile` | `./frontend` | Vite build served by nginx with SPA fallback, long-cache for hashed assets, no-cache for the service worker |

```bash
docker build -t arka-backend ./backend
docker run --env-file backend/.env -p 8000:8000 arka-backend

docker compose --env-file frontend/.env up --build    # both, see setup.md
```

**Why one worker:** the scheduler, the `run-now` cooldown and the `/api/trigger/latest` cache live in process memory. More workers would run duplicate monitoring cycles. Scale by making the cycle external (below), not by adding workers.

## Environment variables

| Where | Variable | Required | Notes |
| --- | --- | --- | --- |
| Backend | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` | yes | Use the secret / `service_role` key, never the anon key |
| Backend | `WEATHER_API_KEY`, `AQI_API_KEY`, `TRAFFIC_API_KEY` | yes for real data | `/health` shows which are set |
| Backend | `ADMIN_API_KEY` | yes in production | Protects `POST /api/trigger/run-now`. Generate: `python -c "import secrets; print(secrets.token_urlsafe(32))"` |
| Backend | `FRONTEND_URL`, `CORS_ORIGINS` | yes | Exact browser origin of the deployed frontend, e.g. `https://arka.vercel.app` |
| Backend | `PAYMENT_MODE` | yes | `sandbox` until a payment gateway exists, otherwise enrollment is refused |
| Backend | `ENABLE_SCHEDULER` | no (default `true`) | See "Scheduler" below |
| Backend | `ARKA_AUTO_TRAIN` | no | The image sets it to `false`; the model is already baked in |
| Frontend (build time) | `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | yes | Anon key only |
| Frontend (build time) | `VITE_API_URL` | yes | Public URL of the backend, no trailing slash |
| Frontend (build time) | `VITE_DEMO_MODE` | no | Keep `false` in production |

Changing a `VITE_*` value requires a **rebuild/redeploy** of the frontend. It is not read at runtime.

## Scheduler: two ways to collect data every 10 minutes

1. **Internal (default).** APScheduler runs inside the API process, and on Render the built-in self-ping (`RENDER_EXTERNAL_URL`) tries to keep the instance awake. Zero setup, but if the host ever sleeps or restarts the instance, collection pauses until it wakes.
2. **External cron (more robust).** Set `ENABLE_SCHEDULER=false` and have a cron service call, every 10 minutes:

   ```bash
   curl -fsS -X POST "$BACKEND_URL/api/trigger/run-now" -H "X-Admin-Token: $ADMIN_API_KEY"
   ```

   Any free cron service works (e.g. cron-job.org). The request also wakes a sleeping instance, so allow a generous timeout (the first call after a sleep can take a minute). `/health` reports `"scheduler_mode": "external-cron"` and stays green. The endpoint has a 60-second cooldown, which is well below the 10-minute cadence.

## Health endpoints

- `GET /` is **liveness** (process is up). Use it for host health checks and the Docker `HEALTHCHECK`, so a database hiccup does not restart a healthy container.
- `GET /health` is **readiness** (model, database, scheduler). It returns 503 `degraded` when something is wrong. Use it for uptime monitoring and as your post-deploy smoke test.

## Supabase checklist for production

- Run `supabase_schema.sql` in the production project. Run `demo_data.sql` only if you want demo accounts, after editing the two UUIDs.
- **Authentication → URL Configuration:** set **Site URL** to the deployed frontend and add `https://<your-frontend>/**` to Redirect URLs, or verification and password-reset emails link to localhost.
- Free Supabase projects can pause after a period of inactivity, so keep the scheduler or an uptime ping running.

## Host configs in this repo

- `render.yaml`: Render Blueprint for the backend (Docker runtime, health check on `/`, secrets prompted in the dashboard).
- `frontend/vercel.json`: SPA rewrite (so `/dashboard` and `/claims` survive a refresh), cache headers and basic security headers.

## Post-deploy smoke test

1. `GET <backend>/health` → 200 and `"status": "ok"`.
2. `POST <backend>/api/trigger/run-now` with `X-Admin-Token` → `"status": "success"`, then `GET <backend>/api/trigger/latest` shows rows.
3. Open the frontend, refresh on `/dashboard` (should not 404), register, verify the email link lands on the deployed site, sign in, enroll a plan, view claims.
4. In the browser console there should be no CORS errors.
