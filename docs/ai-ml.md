# AI / ML Integration

[← Back to README](../README.md)

---

> **Implementation status.** Built: a global linear income model (scikit-learn SGD regressor trained on `backend/data/ARKA_1.csv`), per-worker fine-tuning once a worker has 12 weeks of history, and a rule-based risk score served by `/api/risk/predict-user`. Not yet built: the Random Forest ensemble, the six-layer fraud pipeline, and automatic claim initiation. Weather, AQI, and traffic readings are collected every 10 minutes but are not yet evaluated against the trigger thresholds.

## 6. AI/ML Integration

Three distinct AI/ML pipelines are integrated into the ARKA platform.

---

### 6.1 AI for Risk Assessment — Dynamic Premium Calculation

![Risk Assessment Model](../assets/Risk%20Assessment.png)

Risk Assessment in ARKA serves two purposes: estimating a worker's **predicted weekly income** under normal conditions (used as the baseline for payout calculation), and generating a **risk score** that drives their dynamic weekly premium.

**Input Features:**

- Average deliveries per week
- Average hours worked per week
- Average distance covered per week (km)
- Zone risk score (historical disruption frequency of the worker's delivery zone)
- Performance rating (minor weight)

**The Ensemble Model Approach:**

Rather than relying on a single model, ARKA uses an **ensemble of two complementary models** — a Multi-Linear Regression (MLR) and a Random Forest Regressor (RFR) — combined through a stacking/voting strategy to produce a final prediction that is both accurate and auditable.

> *Step 1 — Individual Model Training & Fine-Tuning*

Both models are trained independently on the worker's historical weekly data and then fine-tuned:

- The **MLR** is fine-tuned by iterating on feature weights and normalisation strategy to minimise mean absolute error on the training set. Its primary value is interpretability — each feature's coefficient is readable and explainable to a regulator or auditor.
- The **RFR** is fine-tuned via hyperparameter search (number of trees, max depth, minimum samples per leaf) to reduce variance without overfitting. It captures non-linear patterns the MLR cannot — such as the compounding effect of bad weather + low delivery zone activity on income.

> *Step 2 — Stacking / Voting Ensemble*

After individual fine-tuning, the two models are combined:

- Both models independently predict the worker's weekly income.
- A **weighted average (soft voting)** is used: the MLR prediction carries higher weight for workers with stable, consistent histories (where linear relationships hold well); the RFR carries higher weight when the worker's data shows high variability or zone-level risk factors dominate.
- For Phase 2, a fixed 50/50 weight split is used as a baseline. In Phase 3, a meta-learner (a lightweight logistic layer) will learn the optimal weighting per worker profile.

> *Step 3 — Output to Income Loss Calculation*

The ensemble's predicted income is used in the payout formula:

```md
Baseline Income  = Average of last 12 weeks' actual income
Predicted Income = Ensemble model output under disruption conditions
Actual Loss      = (Baseline Income − Predicted Income)
Final Payout     = min(Actual Loss, Coverage % × Baseline Income)
```

**Example:**

- Baseline = ₹9,500 | Ensemble predicted income under disruption = ₹4,500
- Loss % = 52.6% → Actual Loss = ₹4,997
- Coverage cap at 2% premium tier (40%) = ₹3,800
- **Final Payout = ₹3,800**

**Why an Ensemble Over a Single Model?**
A single MLR is transparent but can underfit for workers with irregular income. A single RFR is accurate but opaque — hard to justify payouts to a regulator. The ensemble gets the best of both: the RFR improves accuracy, the MLR provides the explainability layer. In the event of a disputed payout, the MLR coefficients can be shown as evidence of how the figure was calculated.

---

### 6.2 AI Pipeline for Fraud Detection

Every claim — whether auto-triggered by the monitoring engine or manually initiated by the worker — is routed through a **multi-layer sequential verification system** before any payout is processed. A claim must pass every layer to be approved. The pipeline is designed to be fast (all layers complete within seconds for auto-triggered claims) and explainable (each rejection carries a specific reason code returned to the worker and logged for audit).

![Fraud Detection Pipeline](../assets/Fraud%20Detection%20Pipeline.png)

The pipeline is triggered by a **Delivery ID** — the unique identifier for a delivery transaction. Using Delivery ID as the entry key (rather than User ID or date alone) ensures that each discrete delivery event can only ever be claimed once, which is the first and most fundamental fraud gate.

The six verification layers are executed in sequence:

1. **Duplicate Delivery ID Check (Layer 1):** A hash-set lookup against the claims database confirms whether this Delivery ID has ever been submitted before. Hash-set lookups operate at O(1) speed, making this the fastest and cheapest rejection possible. If the ID exists in the set, the claim is rejected immediately — no further processing occurs.

2. **Weather Verification (Layer 2):** The Weather API is called with the pickup and drop latitude/longitude coordinates of the delivery. The system calculates the approximate midpoint of the route to represent conditions along the full journey, then compares the returned values — rainfall, temperature, wind speed, visibility, humidity — against the 5 parametric trigger thresholds. If no threshold is breached, the claim is rejected with a specific reason: the weather data does not support a disruption event at this location and time.

3. **Location Verification (Layer 3):** GPS geofencing using the **Haversine distance algorithm** confirms that the worker's recorded coordinates at the time of disruption fall within their registered delivery zone boundary. This layer catches workers attempting to claim for disruptions in zones they do not operate in — a key signal of both opportunistic fraud and coordinated ring activity.

4. **Duplicate Disruption Check (Layer 4):** A sustained disruption event (e.g., a 3-day flood) is treated as a single claimable event, not three separate daily claims. This layer checks whether an active disruption record already exists for the same event, zone, and worker combination. If a record exists and the worker has already been paid for this disruption, the new claim is rejected. If the record exists but the worker has not yet been paid (e.g., they are filing manually while an auto-claim is still processing), the new submission is merged into the open event record — ensuring the worker is paid exactly once per disruption event, without delay.

5. **Weekly Claim Limit Check (Layer 5):** Each worker has a claim frequency ceiling derived from their average deliveries per week and historical claim behaviour. The initial payout rate for new claimants is 100%. After 5 or more approved claims, the rate adjusts to 60% plus a calculated component based on delivery volume. This is not a punitive measure — it is a statistical control that ensures high-frequency claimers are cross-checked more carefully, as genuine disruptions of that frequency are statistically unusual for any single worker.

6. **Anomaly Detection (Layer 6):** A rule-based check combined with a **Decision Tree classifier** evaluates the claim against the worker's historical behavioural baseline. It flags claims filed on days with historically low disruption frequency in the zone, claims submitted outside the worker's typical working hours, and patterns inconsistent with the severity of the reported event. The classifier outputs a **fraud score from 0 to 100**. Scores of 0–35 are auto-approved. Scores of 36–65 are soft-held for manual review with a partial payout released. Scores above 65 are rejected with reason.

---

### 6.3 AI for Real-Time Trigger Monitoring

An automated scheduled pipeline that fetches data from three APIs and evaluates all active users in affected zones:

![Real-Time Trigger Monitoring](../assets/Real%20Time%20Trigger%20Monitoring.png)

- **Weather API** → Rainfall (mm), Temperature (°C), Humidity (%), Wind speed, Visibility, Storm flags
- **AQI API** → Particulate matter (PM2.5/PM10), AQI index value
- **Traffic API** → Road congestion index, route blockage flags

The monitoring engine:

1. Fetches data every 10 minutes for all registered delivery zones
2. Evaluates each zone against the 5 parametric trigger thresholds
3. Identifies all active policyholders in triggered zones
4. Auto-initiates claims for eligible workers (those past 12-week mark, policy active, premium paid for the week)
5. Passes each claim through the fraud detection pipeline
6. Processes payouts for approved claims

---
