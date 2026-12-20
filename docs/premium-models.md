# Weekly Premium Models

[← Back to README](../README.md)

---

## 3. Weekly Premium Models

Weekly pricing is a core constraint of this platform. Gig workers operate on weekly income cycles; so does ARKA.

---

### Model 1 — Percentage-Based Payout

The worker selects a weekly premium as a **percentage of their insured income**. The payout is a fixed multiple of that percentage.

**How it works:**

- The worker agrees to contribute X% of their 12-week average weekly income as their weekly premium.
- In the event of a valid claim, they receive a payout upto **20× their premium contribution** (capped at 60% of their baseline income).

**Example:**

- 12-week average weekly income (baseline) = ₹9,500
- Premium choice = 1% → Weekly premium = ₹95
- Coverage = 20% of baseline = ₹1,900 maximum payout per claim

**Payout Cap Rule:**
If the actual calculated loss exceeds the coverage ceiling, the payout is capped:

```md
Payout = min(Actual Loss, Coverage % × Baseline Income)
```

| Premium % | Weekly Premium Paid | Max Payout |
| --- | --- | --- |
| 1.0% | ₹95.00 | ₹1,900 (20%) |
| 2.0% | ₹190.00 | ₹3,800 (40%) |
| 3.0% | ₹285.00 | ₹5,700 (60%) |

---

### Model 2 — Value-Based Payout

For workers with irregular weekly schedules (seasonal workers, part-timers), this model provides a fixed rupee-value coverage regardless of whether they were active that particular week.

**How it works:**

- The worker selects a flat weekly premium amount (e.g., ₹75/week) paid for a specific time period.
- Each premium week purchased corresponds to a defined coverage value from a tiered table.
- Non-active weeks (where no deliveries were made) still count toward coverage as long as the premium was paid for that week.

**Tiered Coverage Table (Indicative):**

| Weekly Premium Paid | Max Payout |
| --- | --- |
| ₹50 | ₹1,000 |
| ₹75 | ₹1,875 |
| ₹100 | ₹3,000 |

> **Reason for two models:** Model 1 suits high-frequency, consistent workers like Ravi. Model 2 suits seasonal or part-time gig workers whose income is less predictable. Offering both increases accessibility and user base.

---

> **Implementation note:** the app implements the percentage-based model only. Daily/weekly/monthly plans are billing periods priced pro-rata from the weekly premium (see `frontend/src/lib/pricing.js` and `backend/app/services/policy.py`).
