# Persona, Scenario & Claims Workflow

[← Back to README](../README.md)

---

## 1. Persona & Scenario

### Our Persona: Q-Commerce Delivery Partners

We focus on delivery partners working for **Zepto, Blinkit, and Swiggy Instamart** — hyperlocal, high-frequency delivery agents who operate across urban micro-zones and are uniquely vulnerable to short, sharp environmental disruptions.

---

### Meet Ravi — A Real Story Behind the Numbers

**Ravi Sharma**, 27, is a delivery partner with Zepto in **Vadodara, Gujarat**. He has been doing this for 14 months and averages **₹9,500 per week** across roughly 10–12 hours of daily riding. He covers 3 delivery zones: Waghodia, Ajwa, and Harni . Ravi has no fixed salary, no employer-provided safety net, and no savings buffer beyond two weeks. His wife manages a small tiffin service from home; together they support a family of four.

**The disruption hits:**
It's the third week of July. A heavy rainfall warning is issued for Vadodara — 62mm of rain falls in 6 hours. Ravi attempts to complete his morning slot but the roads in Waghodia and Ajwa are waterlogged by 11 AM. The Zepto platform suppresses order volume in his zone automatically. By 3 PM, he has completed only 4 deliveries instead of his usual 22. He earns ₹480 for the day instead of his usual ₹1,900.

By the end of the week, Ravi has lost approximately ₹5,800 in income — more than 60% of his weekly earnings. There is no recourse. No platform compensates for weather-related downtime.

**With ARKA:**
Ravi enrolled in ARKA 14 weeks ago, completing his 12-week eligibility window. He pays a weekly premium of ₹95 (approximately 1% of his average income), deducted automatically via UPI autopay every Monday.

When the rainfall in his zone crosses the parametric threshold of **>15mm in 3 hours**, ARKA's real-time trigger engine detects the disruption automatically. A claim is initiated on his behalf — no form, no call, no proof required. The system cross-references Zepto's delivery activity data, validates his GPS location within the affected zone, checks for duplicate claims, and processes the payout.

Within 4 hours of the disruption being confirmed, ₹1,900 is credited to Ravi's UPI account — 20% of his 12-week average weekly income of ₹9,500. He didn't file anything. He didn't wait weeks. He just received a notification: *"Your ARKA claim has been approved. ₹1,900 has been transferred to your UPI."*

---

## 2. Application Workflow

![Workflow Diagram](../assets/Workflow%20Diagram.jpg)

> **Implementation status.** The worker app covers registration, login (Supabase email and password, not OTP), a dashboard, policy enrollment, and a claims view. Autopay, platform verification, automatic claim initiation, and payouts are not built yet. Claims shown in the demo are seeded rows.

The application workflow is divided into three major sections:

---

### Section 1 — Onboarding

| Step | Description |
| --- | --- |
| Register / Login | Mobile number or email via OTP verification |
| OTP Verification | Phone or email-based identity confirmation |
| Create User Account | User record created in the database |
| Fill Profile Details | City, delivery zone, platform (Zepto/Zomato etc.), average income, working hours, UPI ID |
| Proceed to Policy | User moves to the select insurance policy and risk assessment section |

---

### Section 2 — Policy & Verification

| Step | Description |
| --- | --- |
| Enroll in Insurance Policy | Policy document issued with coverage terms |
| Platform Verification | API or mock call to confirm active delivery partner status |
| Verification Status | If Yes → Proceed to Risk Assessment. If No → Reject |
| Setup Autopay | Weekly UPI debit authorised by the user |
| Policy Active | Coverage begins; System monitors weekly active status |
| Weekly Deductions | Weekly premium deduction from the User's account |
| 12 Active Weeks Check | User becomes **eligible to file or receive claims** only after 12 active premium-paying weeks |
| Risk Assessment — AI Model | Income, delivery zone, and hours analysed to generate a risk profile |
| Calculate Weekly Premium | Dynamic, risk-based pricing using the risk score formula |

> **Note:** The 12-week threshold is a trust-building mechanism. It filters out bad actors enrolling solely to claim during a known upcoming disruption event. Also, weekly Deductions continue after the 12 weeks.

---

### Section 3 — Claims Processing

| Step | Description |
| --- | --- |
| Automated Data Fetch | Weather API, AQI API, and Traffic API data is pulled and stored |
| Detect Disruptions | System scans for parametric threshold breaches (rainfall, temperature, AQI, flood, curfew) |
| Claim Initiation | Auto-triggered by system OR manually initiated by the user |
| Fraud Detection — AI Pipeline | GPS check, activity verification, duplicate claim check, policy active check |
| Claim Valid? | If Yes → Calculate payout. If No → Reject with reason (location mismatch, inactive, duplicate) |
| Risk Assessment — AI Model | Calculate the approx. income earned without disruption |
| Calculate Payout | Based on last 12-week average income and coverage percentage |
| Process Payment | UPI / Payment Gateway (Razorpay sandbox / UPI simulator) |
| Payment Success | Worker notified; Claim record closed |

---
