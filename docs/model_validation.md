# Model Validation — IFRS 9 ECL & CBUAE Reconciliation Tool

**Version:** 0.1
**Date:** 2026-10-19
**Prepared by:** [Your name]
**Purpose:** Document every assumption, parameter, and source used in
the ECL engine and CBUAE reconciliation module. This is the artifact
reviewed by internal audit, external audit, and regulators.

---

## 1. Regulatory Framework

### 1.1 IFRS 9 — Financial Instruments
- **Scope:** Expected Credit Loss (ECL) on financial assets at amortized cost
- **Three-stage model:**
  - Stage 1: 12-month ECL (performing, no SICR)
  - Stage 2: lifetime ECL (SICR observed)
  - Stage 3: lifetime ECL (credit-impaired)
- **Forward-looking:** ECL must reflect probability-weighted macroeconomic scenarios
- **Discounting:** ECL discounted at original effective interest rate (EIR)

### 1.2 CBUAE Circular No. 3/2024
- **Effective date:** 2024-11-01
- **Regulatory floor:** 1.50% of Credit Risk-Weighted Assets (RWA)
- **Impairment reserve:** Non-distributable, appropriated from retained earnings
  - Only applies where **IFRS 9 Stage 1+2 < CBUAE general provision**
  - Formula: `reserve = max(0, CBUAE GP − IFRS 9 Stage 1+2)`
- **Staging overrides:** 30+ DPD = SICR; 3+ deferrals in 24 months = SICR
- **Cure period:** 12 months in Stage 2 before returning to Stage 1
- **Back-transition:** Stage 3 → Stage 2 → Stage 1 (no skipping)

---

## 2. Probability of Default (PD)

### 2.1 Corporate PD (1-year, by rating)

| Rating | 1Y PD | 3Y Cum PD | 5Y Cum PD |
|---|---|---|---|
| AAA | 0.03% | 0.09% | 0.15% |
| AA  | 0.08% | 0.24% | 0.40% |
| A   | 0.20% | 0.60% | 1.00% |
| BBB | 0.60% | 1.80% | 3.00% |
| BB  | 1.80% | 5.30% | 8.60% |
| B   | 5.00% | 14.30% | 22.60% |
| CCC | 15.00% | 38.60% | 55.00% |

**Source:** Calibrated to GCC bank internal rating models, benchmarked
to S&P and Moody's through-the-cycle PD curves.

### 2.2 Retail PD (by DPD bucket)

| Product | Current | 1-29 DPD | 30-59 DPD | 60-89 DPD | 90+ DPD |
|---|---|---|---|---|---|
| Mortgage | 0.50% | 1.20% | 3.50% | 8.00% | 25.00% |
| Personal Loan | 2.50% | 5.00% | 12.00% | 22.00% | 45.00% |
| Credit Card | 4.00% | 8.00% | 18.00% | 32.00% | 55.00% |

**Source:** Published UAE retail credit loss curves; adjusted for
CBUAE SME supporting factor where applicable.

### 2.3 SME PD (by years in business)

| Years | PD |
|---|---|
| < 2 | 6.50% |
| 2-5 | 4.00% |
| 5-10 | 2.50% |
| > 10 | 1.50% |

**Source:** GCC SME credit risk benchmarks.

---

## 3. Loss Given Default (LGD)

### 3.1 Secured LGD (by collateral type and LTV)

| Collateral | LTV < 60% | 60-80% | 80-100% | > 100% |
|---|---|---|---|---|
| Residential property | 15% | 25% | 40% | 55% |
| Commercial property | 25% | 35% | 50% | 65% |
| Vehicle | 30% | 45% | 60% | 75% |
| Cash / deposits | 5% | 5% | 5% | 5% |
| Guarantee | 20% | 30% | 45% | 60% |

### 3.2 Unsecured LGD

| Segment | Base LGD | Downturn LGD |
|---|---|---|
| Corporate | 65% | 75% |
| Retail | 75% | 85% |
| Credit card | 85% | 90% |

**Source:** Basel III Foundation IRB supervisory LGD values, adjusted
for GCC market conditions.

---

## 4. Exposure at Default (EAD)

**Formula:** `EAD = drawn_balance + (undrawn × CCF)`

### Credit Conversion Factors (CCF)

| Facility type | CCF |
|---|---|
| Term loan (fully drawn) | 100% |
| Revolving credit facility | 75% |
| Credit card (undrawn) | 75% |
| Trade finance (LC) | 50% |
| Guarantees | 50% |
| Committed undrawn | 40% |

**Source:** Basel III standardized approach, Table 1.

---

## 5. Macroeconomic Scenarios

### 5.1 UAE Scenario Variables (Dec 2025 vintage)

| Variable | Base | Upside | Downside |
|---|---|---|---|
| Brent oil (USD/bbl) | 73.5 | 77.9 | 58.6 |
| Real GDP growth | 3.1% | 4.9% | -2.2% |
| Non-oil GDP growth | 4.2% | 5.0% | 2.8% |
| CPI inflation | 1.7% | 1.8% | 1.1% |
| Dubai real estate index | +7.0% | +15.2% | 0.0% |
| Unemployment rate | 2.7% | 2.4% | 4.5% |

**Source:** CBUAE, IMF World Economic Outlook, bank disclosures.

### 5.2 Scenario Weights (default, overridable per client)

| Scenario | Weight |
|---|---|
| Upside | 10% |
| Base | 30% |
| Downside | 60% |

**Rationale:** Reflects current geopolitical stress in the region.
Consistent with ADCB and FAB disclosures (Q1 2026).

### 5.3 PD Elasticities (relative, by segment)

PD elasticity = fraction of base PD that changes per unit macro shift.

Examples:
- 1 pp GDP rise → 6% lower corporate PD
- 1 pp unemployment rise → 8% higher retail PD
- 10 USD oil rise → 8% lower oil & gas PD

**Source:** Calibrated to GCC bank internal stress-test models.

---

## 6. Discounting

**Discount factor:** `1 / (1 + EIR)^t`

### Effective Interest Rate (EIR) by segment

| Segment | EIR |
|---|---|
| Corporate real estate | 5.5% |
| Corporate trading | 6.0% |
| Corporate oil & gas | 6.5% |
| SME | 7.5% |
| Retail mortgage | 4.5% |
| Retail personal | 9.0% |
| Credit card | 18.0% |
| Islamic Murabaha | 5.5% |

**Source:** UAE mid-tier bank product pricing; Islamic Murabaha treated
as profit rate (equivalent EIR).

---

## 7. Staging Rules

### 7.1 IFRS 9 Baseline
- Stage 1: Performing, no SICR
- Stage 2: SICR observed
- Stage 3: Credit-impaired (90+ DPD or default indicator)

### 7.2 CBUAE Overrides
- **30 DPD** → automatic SICR (Stage 2)
- **3+ deferrals in 24 months** → SICR (wholesale & SME)
- **12-month cure period** before back-transition
- **Stage 3 → Stage 2 → Stage 1** (no skipping)

**Source:** CBUAE Circular 3/2024, Article 7.

---

## 8. Credit RWA (Basel III Standardized)

### Risk weights applied

| Asset class | Risk weight |
|---|---|
| Residential mortgage (LTV ≤ 80%) | 35% |
| Residential mortgage (LTV > 80%) | 50% |
| Corporate (AAA/AA) | 20% |
| Corporate (A) | 50% |
| Corporate (BBB) | 75% |
| Corporate (BB) | 100% |
| Corporate (B/CCC) | 150% |
| SME | 85% |
| Retail personal | 75% |
| Credit card | 75% |

**Source:** CBUAE Basel III Capital Regulations, Standardized Approach.

---

## 9. CBUAE Reconciliation Logic
Credit RWA = Σ(EAD × risk_weight)
CBUAE General Prov. = 1.50% × Credit RWA
IFRS 9 Stage 1+2 = From ECL engine
Impairment Reserve = max(0, CBUAE GP − IFRS 9 Stage 1+2)


**Journal entry (when reserve > 0):**
Dr. Retained Earnings Reserve amount
Cr. Non-Distributable Impairment Reserve Reserve amount


**Source:** CBUAE Circular 3/2024, Article 6.

---

## 10. Known Limitations

1. **No EIR per loan.** Uses segment-level average EIR. Production
   would use contractual EIR per loan.
2. **No lifetime PD term structure decay for corporate rated loans.**
   Uses published cumulative table linearly.
3. **No recovery cash flow timing.** Stage 3 ECL assumes straight-line
   discount over remaining maturity.
4. **No watchlist / forbearance override.** Staging only uses DPD and
   deferral triggers; no management overlay.
5. **No FX translation.** Multi-currency loans use AED equivalent at
   reporting date; FX rate not modelled.
6. **No model backtesting.** No historical PD/LGD backtest results
   included (requires 3+ years of loan-level data).

**These are consciously deferred for V1 demo. Production use would
address each before regulatory submission.**

---

## 11. Validation Checklist (for Internal Audit)

| Item | Status |
|---|---|
| Staging logic traces to Circular 3/2024 Article 7 | ✅ |
| Impairment reserve formula matches Article 6 | ✅ |
| Risk weights trace to Basel III Standardized | ✅ |
| Scenario weights documented and overridable | ✅ |
| EIR per segment documented | ✅ |
| All parameters externalized to rules.yaml | ✅ |
| Audit trail produced on every calculation | ✅ |

---

## 12. Sign-off

| Role | Name | Date |
|---|---|---|
| Model owner | [Your name] | — |
| Risk committee | — | — |
| Internal audit | — | — |
| CFO | — | — |