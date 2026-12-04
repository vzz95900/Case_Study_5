# What OSHA Accident Reports Can and Cannot Say: Data Limitations & Risk Fallacies

> **Executive Summary:** OSHA accident abstracts tell us **what fails when severe incidents happen** (conditional hazard mechanisms and severity conditional on an incident). They **cannot** tell us **which construction activity is inherently riskier** per hour worked, because the dataset is a **numerator-only, severity-filtered convenience sample** with zero exposure denominator.

---

## 1. Why Accident Counts $\neq$ Activity Risk

In occupational epidemiology, true activity risk (incidence rate) is defined as:

$$\text{Risk}(\text{Activity } A) = \frac{\text{Number of Incidents in Activity } A}{\text{Total Worker-Hours Exposed to Activity } A}$$

OSHA accident investigation abstracts provide **only the numerator** (and only a biased subset of it). Without the denominator—person-hours, crew counts, or linear/square meters of work performed—comparing raw incident counts across activities conflates **hazard intensity** with **exposure volume**.

### Concrete Example: Workforce Size Confounding
Suppose `Concreting` accounts for 450 severe accidents in the dataset and `Trenching/Excavation` accounts for 180.
- A naive reading concludes concreting is $2.5\times$ more dangerous than trenching.
- In reality, if U.S. construction workers spend $10\times$ more person-hours pouring/finishing concrete than working inside deep trenches, trenching carries a **$4\times$ higher fatality/injury rate per hour worked** (`180 / H` vs `450 / 10H`).

---

## 2. Four Core Structural Biases in OSHA (2015–2017) Data

### A. Missing Exposure Denominator (No Person-Hours)
- The CSV contains project metadata (`Project Cost`, `Building Stories`, `Construction End Use`) for investigated incidents only.
- It contains **no baseline data** on total active construction sites, total hours worked per trade, seasonal labor fluctuations, or non-accident shifts.
- Consequently, we can compute **conditional severity** $P(\text{Fatality} \mid \text{Incident}, \text{Activity}, \text{Cause})$, **not** absolute risk $P(\text{Incident} \mid \text{Activity})$.

### B. Severe-Outcome & Reporting Threshold Bias (Left-Truncation)
- Starting January 1, 2015, OSHA required employers to report **all work-related fatalities within 8 hours** and **all in-patient hospitalizations, amputations, and losses of an eye within 24 hours**.
- Minor injuries (first-aid cases, sprains, cuts treated in ER without admission) and **near-misses** are systematically absent.
- **Result:** The dataset over-represents high-energy mechanisms (`Fall from height`, `Electrocution`, `Trench/cave-in`) and under-represents chronic/cumulative hazards (silica dust, noise-induced hearing loss, musculoskeletal strain) and early warning precursors.

### C. Underreporting & Jurisdictional Asymmetry
- Small subcontractors, informal/day-labor crews, and non-union residential sites underreport hospitalizations far more than large unionized commercial contractors, creating **reporting-propensity bias**.
- State-plan states vs. federal OSHA jurisdictions historically had uneven inspection triggers and narrative detail depth.
- Multi-employer worksites often misattribute the injured worker's trade or `Construction End Use`.

### D. Narrative Completeness & Hindsight Bias
- Abstracts are written *after* an OSHA Compliance Safety and Health Officer (CSHO) investigates.
- Severe/fatal events receive lengthy, multi-paragraph investigations citing missing controls (`no harness`, `unshored trench`), whereas non-fatal hospitalizations may have 1–2 sentence employer-called summaries where `missing_control` is omitted (`None stated`).
- Treating `None stated` as *"all controls were present"* is a classic **missing-not-at-random (MNAR)** error.

---

## 3. What the Data *Can* vs. *Cannot* Support

| Question | Valid with OSHA 2015–2017? | Why / Caveat |
| :--- | :---: | :--- |
| *"When a trench cave-in happens, how often is it fatal vs. hospitalization?"* | **Yes** | Conditional severity $P(\text{Fatal} \mid \text{Trench/cave-in})$ is well-observed because both fatalities and hospitalizations are reportable. |
| *"Which `(activity, cause)` pairs recur in severe incidents and what controls were missing?"* | **Yes** | Qualitative/structured mechanism mining and pre-task checklist grounding are directly supported by narratives. |
| *"Is Roofing safer than Scaffolding?"* | **No** | Cannot rank activity risk without trade-specific person-hours (BLS Current Population Survey / payroll hours). |
| *"Did safety controls fail more often in 2016 than 2015?"* | **No** | Reporting rule adoption (2015) caused ramp-up in hospitalization reporting compliance, creating spurious trend artifacts. |
| *"What is the #1 daily hazard on site?"* | **No** | High-frequency low-severity near-misses (trips, minor shocks, dropped tools) are invisible in OSHA severe-injury logs. |

---

## 4. What Would Be Needed for True Risk Estimation?

To move from **hazard pattern retrieval** to **quantitative risk scoring**, an organization would need to pair incident logs with:
1. **Exposure Denominators:** Daily digital attendance / biometric gate logs tagged by trade & activity (e.g., *scaffold hours*, *crane lift cycles*, *trench linear meters*).
2. **Near-Miss & Unsafe-Condition Logs:** Internal daily safety observations (Toolbox Talks / WhatsApp site reports) capturing the base of Heinrich's safety pyramid.
3. **Inspection Audit Pass/Fail Rates:**Denominator of *compliant* vs. *non-compliant* inspections so `missing_control` prevalence can be measured against baseline compliance.
