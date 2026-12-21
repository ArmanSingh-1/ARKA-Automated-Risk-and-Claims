# Adversarial Defense & Anti-Spoofing

[← Back to README](../README.md)

---

## 7. Adversarial Defense & Anti-Spoofing Strategy

> **Context:** A coordinated syndicate of 500 delivery workers organized via Telegram was found to be using GPS-spoofing applications to fake their locations inside red-alert weather zones — while physically sitting at home — in order to trigger mass false payouts on a competing parametric platform. ARKA's architecture is designed to be resilient against exactly this class of attack.

---

### 7.1 The Differentiation — Genuine Worker vs. GPS Spoofer

The core insight is this: **GPS coordinates are just one signal. A real delivery partner in a disruption zone leaves dozens of corroborating digital footprints. A spoofer fakes only one.**

ARKA's anti-spoofing layer cross-references GPS with a multi-signal behavioral fingerprint:

| Signal | Genuine Stranded Worker | GPS Spoofer (at home) |
| --- | --- | --- |
| **Platform activity (Zepto/Zomato API)** | Marked as "unavailable" or "no orders in zone" by the platform itself | Platform may still show them as "online" and receiving order pings |
| **Accelerometer / motion data** | Motion pattern consistent with a stationary or slowly moving person in bad weather | Completely static — no micro-vibrations consistent with outdoor activity |
| **Last known delivery location** | Last completed delivery was within or near the disruption zone | Last completed delivery was in a different zone, hours before the event |

**Implementation:** The ARKA mobile app collects the last known location of the delivery partner from the platform API, along with real-time GPS data and the registered zone data. This data is bundled with each claim and scored by the fraud pipeline before any payout is processed.

---

### 7.2 The Data — Detecting a Coordinated Fraud Ring

Individual spoofers are detectable. A coordinated ring of 500 requires a second layer of analysis that looks at the **collective pattern**, not just individual claims. The following data points are analyzed at a population level:

**Temporal Clustering Analysis**
A genuine weather disruption causes organic, staggered claim initiations — workers notice the disruption at different times and file accordingly. A coordinated ring receives a Telegram notification at the same moment and triggers claims within seconds of each other. ARKA detects this through a real-time velocity check:

| Check | Logic | Action |
| --- | --- | --- |
| Baseline velocity | Historical average claims per zone per hour | Stored per zone in DB |
| Spike detection | If claims in zone X within 10 minutes > 3× baseline | Flag entire zone batch |
| Outcome | Flagged batch held; each individual claim scored independently | Escalated to admin for syndicate review |

This means a genuine mass disruption (where many workers legitimately claim at once) is still handled correctly — each individual claim in the flagged batch goes through full fraud scoring independently. Only claims that also fail individual-level checks are rejected.

**Historical Behavioral Deviation Score**
Every worker has a behavioral baseline — their typical working hours, average active days per week, zones they operate in. A claim that falls entirely outside this baseline (e.g., a worker who never operates in Andheri East suddenly claims a disruption there) is scored as high-anomaly by the Random Forest fraud model.

**Summary — Data Points Used for Ring Detection:**

| Data Point | Purpose |
| --- | --- |
| Claim timestamp spread (seconds between filings) | Temporal clustering → coordinated trigger detection |
| Platform API active/inactive status | Worker online on Zepto = not stranded |
| Last delivery zone vs claimed zone | Behavioral baseline deviation |
| Historical claim frequency | Sudden first-time claimers in a coordinated group |

---

### 7.3 The UX Balance — Protecting Honest Workers from False Flags

The biggest risk of a robust fraud system is **false positives** — flagging an honest worker who is genuinely stranded but happens to have a weak GPS signal or a patchy mobile connection in bad weather. This is not just a UX problem; it is a trust problem. A worker who gets wrongly rejected once will never use the platform again.

ARKA handles flagged claims through a **tiered review system** — not a binary approve/reject:

```md
Claim Submitted
      │
      ▼
Fraud Pipeline Score
      │
      ├── Score 0–35 (Low Risk) ─────────────────► Auto-Approve → Instant Payout
      │
      ├── Score 36–65 (Medium Risk / Ambiguous) ──► SOFT HOLD: Partial Payout + Review
      │                                              ├── 50% payout released immediately
      │                                              ├── Worker notified with clear reason
      │                                              ├── 24-hour review window
      │                                              └── Worker can submit supplementary evidence
      │
      └── Score 66–100 (High Risk) ─────────────► Hold + Human Review Flag
                                                   ├── No payout until reviewed
                                                   ├── Worker notified immediately (not silent rejection)
                                                   └── Escalated to admin dashboard
```

**Key principles for the honest worker experience:**

**Transparent Communication, Not Silent Rejection**
When a claim is soft-held, the worker receives an immediate push notification:
> *"Your claim is being verified. This usually takes under 24 hours. If confirmed, your payout will be processed without delay. No action needed from you right now."*

The message is reassuring, not accusatory. The worker is never told they are "suspected of fraud."

**Supplementary Evidence Window (Optional, Not Mandatory)**
Workers in the soft-hold tier can optionally submit a photo of their surroundings (flooded road, waterlogged lane) or a screenshot showing their delivery app marked as "no orders available in your zone." This is never required for genuine workers — it is offered as an accelerator to clear their claim faster.

**Appeal Mechanism**
Any rejected claim can be appealed once within 48 hours. The appeal triggers a fresh human review by the ARKA admin team with full claim metadata visible. Workers receive the appeal outcome with a written explanation — not just "rejected."

---

> **Architectural Note:** The anti-spoofing layer described above is a **non-invasive, passive data collection** model. The ARKA app does not track workers continuously. Sensor and network data is collected **only at the moment a claim event is detected** — not stored permanently. This is clearly communicated to workers at onboarding to build trust and address privacy concerns.

---
