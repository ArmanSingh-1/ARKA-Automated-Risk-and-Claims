# Platform Choice — Web & Mobile

[← Back to README](../README.md)

---

## 5. Platform Choice — Web & Mobile

### Decision: Dual-Platform — Progressive Web App (PWA) for Workers, Web Dashboard for Admin

> **Implementation status.** The worker PWA is built, including install-to-home-screen and service-worker caching. The admin dashboard and push notifications are not built yet.

---

### Why Not a Native App?

Building separate native apps for Android and iOS would split the team's development bandwidth at exactly the wrong time — Phase 2 requires the full focus on backend pipelines, ML models, and claims logic. More critically, a Play Store / App Store distribution model creates a barrier for gig workers: app update friction, device storage concerns, and the fact that many delivery partners in Tier-2 cities are on entry-level Android devices with limited app management habits.

A **Progressive Web App (PWA)** solves all of this while delivering an experience that is functionally indistinguishable from a native app for 95% of the worker journey.

---

### What is a PWA and How Does ARKA Use It?

A PWA is a React web application enhanced with three core browser technologies that give it native-app capabilities:

**1. Service Worker — Offline-First Resilience**
A Service Worker is a background JavaScript process that sits between the app and the network. For ARKA, this means:

- A worker can open the app, check their policy status, and view their last payout — even with zero network connectivity (common during heavy rain or in low-signal delivery zones).
- Claim status and profile data are cached locally on the device. The app syncs automatically when connectivity is restored.
- During a disruption event (when network is most unreliable), the worker still sees a clear status screen rather than a broken loading spinner.

**2. Web App Manifest — Install to Home Screen**
The manifest file tells the browser how to present the app when installed. Once a worker visits the ARKA URL and taps "Add to Home Screen" (prompted automatically by Android Chrome):

- The app launches in full-screen mode with no browser chrome — identical to a native app launch experience.
- It appears on the home screen with the ARKA icon and name, just like Zepto or Swiggy.
- No Play Store. No download. No update friction — the app updates silently in the background.

**3. Push Notifications — The Critical UX Requirement**
This is the most important PWA capability for ARKA. Claim payouts and disruption alerts are time-sensitive. Using the Web Push API:

- Workers receive push notifications on their lock screen the moment a claim is approved or a payout is processed — even when the app is not open.
- The system sends an alert the instant a parametric trigger is detected in their zone: *"Heavy rain alert in your delivery zone. If you're unable to work, a claim may be auto-initiated."*
- Workers are notified of weekly premium deductions, policy renewal reminders, and claim review updates.

---

### Why Web for the Admin / Insurer Dashboard

The admin-side interface — fraud monitoring, loss ratio analytics, zone risk heatmaps, and claim review queues — is accessed on desktop by administrators, not field workers. This benefits from full screen real estate and does not need PWA installation or push capabilities. A standard React web app served at a separate `/admin` route is the right fit.

---

### Feature Split

| Feature | Worker (PWA — Mobile) | Admin (Web — Desktop) |
| --- | --- | --- |
| Onboarding & Registration | Primary | — |
| Policy Enrollment & Autopay | Primary | — |
| Claim Notifications (Push) | Lock-screen push | Dashboard alert |
| Payout Status | In-app (cached offline) | Dashboard |
| Disruption Alert | Push + in-app banner | Zone map alert |
| Risk Analytics | — | Primary |
| Fraud Monitoring & Review | — | Primary |
| Zone Disruption Heatmap | Simplified view | Full analytics |
| Claim Appeal Submission | In-app form | — |

---

### Why PWA is the Right Call for India's Gig Workers Specifically

- **Low-end Android coverage:** PWAs run on any device with a modern browser. No minimum specs beyond what Zepto or Swiggy already require.
- **Data-light:** Service Worker caching means the app loads from local storage after the first visit — minimal data usage on subsequent opens, important for workers on limited mobile data plans.
- **No update management:** Workers never need to manually update the app. The Service Worker fetches the latest version in the background on each visit.
- **Single codebase:** One React codebase serves both the mobile PWA and the admin dashboard, reducing development overhead significantly in a 6-week sprint.

---
