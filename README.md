# ARKA — Automated Risk and Claims

## AI-Powered Parametric Insurance for India's Gig Economy

ARKA, built by MainQuest, protects q-commerce delivery partners from income loss caused by weather, air quality, and traffic disruptions. When a measurable trigger is breached in a worker's delivery zone, ARKA starts a claim automatically: no forms, no calls, no proof required.

## Key features

- **Parametric triggers.** Heavy rainfall, extreme heat, severe AQI, flooding, and traffic lockdowns are checked against fixed thresholds in each worker's zone.
- **Automated claims.** Every claim passes a multi-layer fraud pipeline that returns a score from 0 to 100.
- **Risk-based weekly premiums.** Premiums are priced from an income model (an SGD regressor, fine-tuned per worker once they have 12 weeks of history), and claims are scored by a Random Forest fraud classifier.
- **Worker app.** A React and Vite progressive web app for onboarding, policy enrollment, and claim status.

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | React, Vite, PWA |
| Backend | Python 3.12, FastAPI, APScheduler, managed with [uv](https://docs.astral.sh/uv/) |
| Database and auth | Supabase (PostgreSQL) |
| ML | scikit-learn, pandas, NumPy |
| External data | Weather, AQI, and traffic APIs |

## Quick start

Full instructions are in [docs/setup.md](docs/setup.md). In short:

1. Create a Supabase project, then run `supabase_schema.sql` and `demo_data.sql` in the SQL Editor.
2. Start the backend:

   ```bash
   cd backend
   uv sync
   uv run uvicorn main:app --reload --port 8000
   ```

3. Start the frontend:

   ```bash
   cd frontend
   npm install
   npm run dev        # http://localhost:5173
   ```

## Documentation

| Document | What it covers |
| --- | --- |
| [Overview](docs/overview.md) | Persona, scenario, and the onboarding and claims workflow |
| [Premium models](docs/premium-models.md) | The two weekly premium models and their payout rules |
| [Parametric triggers](docs/parametric-triggers.md) | The five triggers, their thresholds, and the payout scale |
| [Platform](docs/platform.md) | Why a PWA, and the worker and admin feature split |
| [AI / ML](docs/ai-ml.md) | Risk assessment, fraud detection pipeline, and trigger monitoring |
| [Anti-spoofing](docs/anti-spoofing.md) | GPS-spoofing defence and the honest-worker review process |
| [Architecture](docs/architecture.md) | Tech stack, system diagram, and key design decisions |
| [Setup](docs/setup.md) | Local setup, environment variables, and database seeding |

## Repository layout

```md
backend/            FastAPI app, risk and trigger services (pyproject.toml + uv.lock)
frontend/           React + Vite PWA
assets/             Diagrams used in the documentation
docs/               Detailed documentation
docker-compose.yml  Local full-stack run (backend + frontend)
render.yaml         Render blueprint for the backend
supabase_schema.sql Database schema (run first)
demo_data.sql       Demo users and claims (run second)
```

## Status

Prototype built for Guidewire DEVTrails 2026.

| Works today | Planned |
| --- | --- |
| Worker app: registration, login, dashboard, policy enrollment, claims view | Automatic claim initiation from trigger data |
| Weather, AQI, and traffic collection every 10 minutes | Six-layer fraud pipeline and payouts |
| Income baseline model and risk score API | Simulated delivery-partner integration and an admin dashboard |
| Supabase database with demo data; Docker images and a Docker Compose stack | CI/CD and a live hosted deployment |

---

*ARKA by MainQuest. Because every delivery partner deserves a safety net.*
