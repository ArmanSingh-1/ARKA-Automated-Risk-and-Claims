# Parametric Triggers

[← Back to README](../README.md)

---

> **Implementation status.** The backend collects weather, AQI, and traffic readings every 10 minutes into the `trigger_data` table. It does not yet compare them with these thresholds or create claims.

## 4. Parametric Triggers

Parametric insurance pays out when a pre-defined, objectively measurable condition is met — no subjective claim assessment needed. Below are the **5 core triggers** for our Q-Commerce Delivery persona, with defined thresholds sourced from IMD (India Meteorological Department) advisory standards.

---

| # | Trigger | Data Source | Threshold | Disruption Classification |
| --- | --- | --- | --- | --- |
| 1 | **Heavy Rainfall** | Weather API (WeatherAPI.com; IMD alerts) | > 15mm in 3 hours OR > 35mm in 6 hours within delivery zone | Red — full disruption |
| 2 | **Extreme Heat** | Weather API | Temperature > 43°C AND Humidity > 40% for > 4 consecutive hours | Orange — partial disruption |
| 3 | **Severe Air Quality (AQI)** | AQI API (WAQI / aqicn.org) | AQI > 300 (Hazardous) sustained for > 3 hours | Orange — partial disruption |
| 4 | **Traffic Lockdown / Curfew** | Traffic API + Manual Flag | Road congestion index > 90% across ≥ 3 major arterials OR govt. curfew notice flag | Red — full disruption |
| 5 | **Flood / Waterlogging** | Weather API + AQI API composite | Rainfall > 50mm in 6 hours AND waterlogging alert issued for delivery zone | Red — full disruption |

**Disruption Payout Scale:**

- Red (Full Disruption): 100% of eligible payout
- Orange (Partial Disruption): 50% of eligible payout
- Yellow (Minor Disruption): 25% of eligible payout (optional tier — to be finalised)

> All thresholds are geo-fenced to the **worker's registered delivery zone** (latitude/longitude bounding box). A disruption in another city does not trigger a payout for a worker registered in Vadodara.

---
