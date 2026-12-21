# Tech Stack & System Architecture

[← Back to README](../README.md)

---

> **Implementation status (December 2026).** This document describes the target design. The current prototype differs as follows:
>
> | Component | Design | Current build |
> | --- | --- | --- |
> | Auth | Firebase, OTP, JWT | Supabase Auth with email and password |
> | Database | PostgreSQL | Supabase (PostgreSQL) |
> | Duplicate-claim cache | Redis | Not built |
> | Payments | Razorpay / UPI simulator | Not built |
> | Claims, fraud pipeline, payouts | FastAPI modules | Not built. Claims shown in the demo are seeded rows |
> | Admin dashboard | `/admin` web app | Not built |
> | Trigger monitoring | Runs hourly | Runs every 10 minutes and stores readings, but does not yet evaluate triggers |
> | Hosting | Docker images; frontend on a static host, backend on a container host | See [deployment.md](deployment.md). CI/CD is planned |

## 8. Tech Stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| **Frontend** | React JS (PWA) | Worker-facing UI + Admin dashboard |
| **Backend** | Python — FastAPI | REST API, ML model serving, claim processing |
| **ML / Data** | scikit-learn, pandas, NumPy | Risk assessment models, fraud detection |
| **Database** | PostgreSQL | User records, policy data, claims, weekly delivery data |
| **Cache / Lookup** | Redis | Hash-set for Delivery ID duplicate checks (fast O(1) lookup) |
| **External APIs** | OpenWeatherMap, OpenAQ (CPCB), Google Maps / TomTom | Weather, AQI, traffic triggers |
| **Payment** | Razorpay (test mode) / UPI Simulator | Premium autopay, claim payout |
| **Scheduler** | APScheduler (Python) | Daily data fetch, automated trigger monitoring |
| **Auth** | Firebase Authentication / JWT | OTP-based login |
| **Hosting** | To be decided (AWS / Railway / Render for demo) | Deployment |

---

## 9. System Architecture Overview

ARKA is built as a three-tier architecture: a React PWA frontend, a FastAPI Python backend, and a set of decoupled background services for data ingestion, ML inference, and payment processing. Every component is stateless and independently scalable.

```md
╔══════════════════════════════════════════════════════════════════════════════╗
║                         FRONTEND — React PWA                                 ║
║                                                                              ║
║   ┌─────────────────────────────┐    ┌─────────────────────────────────┐     ║
║   │    WORKER APP (Mobile PWA)  │    │   ADMIN DASHBOARD (Web)         │     ║
║   │                             │    │                                 │     ║
║   │  • Onboarding & KYC         │    │  • Fraud Review Queue           │     ║
║   │  • Policy Enrollment        │    │  • Zone Risk Heatmap            │     ║
║   │  • Claim Status             │    │  • Loss Ratio Analytics         │     ║
║   │  • Push Notifications       │    │  • Predictive Disruption View   │     ║
║   │  • Payout History           │    │  • Worker Activity Monitor      │     ║
║   └──────────────┬──────────────┘    └────────────────┬────────────────┘     ║
║                  │  Service Worker (Offline Cache)    │                      ║
╚══════════════════╪════════════════════════════════════╪══════════════════════╝
                   │         HTTPS / REST API           │
╔══════════════════╪════════════════════════════════════╪════════════════════╗
║                  ▼    BACKEND — FastAPI (Python)      ▼                    ║
║                                                                            ║
║   ┌──────────┐ ┌──────────┐ ┌──────────────┐ ┌──────────┐ ┌─────────────┐  ║
║   │   Auth   │ │Onboarding│ │Policy & Risk │ │  Claims  │ │  Payout     │  ║
║   │  Module  │ │ Module   │ │   Engine     │ │   API    │ │  Processor  │  ║
║   │          │ │          │ │              │ │          │ │             │  ║
║   │OTP/JWT   │ │Profile   │ │Premium calc  │ │Fraud     │ │UPI Debit    │  ║
║   │Firebase  │ │KYC verify│ │Risk scoring  │ │pipeline  │ │Payout push  │  ║
║   └────┬─────┘ └────┬─────┘ └─────┬────────┘ └───┬──────┘ └────┬────────┘  ║
║        │            │             │              │             │           ║
╚════════╪════════════╪═════════════╪══════════════╪═════════════╪═══════════╝
         │            │             │              │             │
    ┌────▼────┐  ┌────▼────┐   ┌────▼────┐    ┌────▼────┐   ┌────▼────────┐
    │ Firebase│  │Postgres │   │scikit-  │    │  Redis  │   │  Razorpay   │
    │  Auth   │  │   DB    │   │ learn   │    │  Cache  │   │  (sandbox)  │
    │         │  │         │   │ Models  │    │         │   │  UPI Sim.   │
    │OTP store│  │Users    │   │SGD Risk │    │Delivery │   │             │
    │JWT keys │  │Policies │   │RF Fraud │    │ID Hash  │   │Autopay      │
    │         │  │Claims   │   │planned  │    │Set (O1) │   │Payout       │
    │         │  │Payouts  │   │         │    │Session  │   │             │
    └─────────┘  └─────────┘   └────┬────┘    └─────────┘   └─────────────┘
                                    │
╔═══════════════════════════════════╪════════════════════════════════════════╗
║          BACKGROUND SERVICES      │    (APScheduler — runs every 10 min)   ║
║                                   ▼                                        ║
║   ┌───────────────────────────────────────────────────────────────────┐    ║
║   │                  TRIGGER MONITORING ENGINE                        │    ║
║   │                                                                   │    ║
║   │   Fetch ──► Evaluate ──► Detect ──► Initiate ──► Fraud ──► Pay    │    ║
║   └───────────────────────────────┬───────────────────────────────────┘    ║
║                                   │                                        ║
║               ┌───────────────────╪──────────────────┐                     ║
║               ▼                   ▼                  ▼                     ║
║          ┌───────────┐       ┌───────────┐      ┌───────────┐              ║
║          │ Weather   │       │  AQI API  │      │ Traffic   │              ║
║          │    API    │       │ (CPCB /   │      │    API    │              ║
║          │           │       │  OpenAQ)  │      │           │              ║
║          │Rain,Temp  │       │ PM2.5/PM10│      │Congestion,│              ║
║          │Humidity   │       │ AQI Index │      │Blockages  │              ║
║          │Wind,Storm │       │           │      │           │              ║
║          └───────────┘       └───────────┘      └───────────┘              ║
╚════════════════════════════════════════════════════════════════════════════╝
```

### Key Architectural Decisions

**Why FastAPI over Django/Flask?**
FastAPI is async-native, which is critical for ARKA's claims pipeline — multiple concurrent API calls (Weather API, AQI API, location verification) need to resolve in parallel for each claim, not sequentially. FastAPI's automatic OpenAPI documentation also makes it easier to mock and test API contracts during development.

**Why Redis for Delivery ID deduplication?**
Duplicate claim prevention is the highest-traffic, lowest-latency operation in the system. Checking a hash-set in Redis is an O(1) in-memory operation that completes in under 1ms. Using PostgreSQL for this check would introduce disk I/O on every single claim — Redis eliminates this bottleneck entirely.

**Why PostgreSQL over NoSQL?**
Insurance data has inherent relational structure: a Worker has Policies, Policies have Claims, Claims have Payouts. The integrity constraints and ACID compliance of PostgreSQL are non-negotiable for financial data. NoSQL's schema flexibility is a liability, not an asset, in this domain.

**Why APScheduler over a dedicated queue (Celery/RabbitMQ)?**
For a Phase 1–2 prototype, APScheduler embedded in the FastAPI process is sufficient. The trigger monitoring job runs every 10 minutes and is not latency-critical. A migration path to Celery + Redis as a proper task queue is planned for Phase 3 if claim volume requires it.

---

> **Note on the 12-Week Premium Logic:** Workers pay their selected weekly premium from the moment they enroll. The initial premium is calculated using the self-reported income and zone data provided during onboarding — this serves as an estimate. After 12 active weeks, the AI Risk Assessment model recalculates the premium using actual verified delivery data, and the worker's premium is adjusted accordingly going forward. This is clearly disclosed at onboarding.

---

*ARKA by MainQuest — Because every delivery partner deserves a safety net.*
