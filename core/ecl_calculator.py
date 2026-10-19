"""
ECL calculator — the heart of the engine.

Implements IFRS 9 ECL math:

    ECL = PD × LGD × EAD × DiscountFactor

Where:
  Stage 1: PD = 12-month PD
  Stage 2: PD = lifetime PD
  Stage 3: PD = 100% (already in default)

Discounting uses the effective interest rate (EIR).
For V1 we use a configurable flat EIR per segment.
"""

from datetime import date
from typing import Optional

from core.models import (
    Loan, Stage, StagingResult, LoanECLResult, ECLResult,
    Segment,
)
from core.pd_lgd_curves import (
    get_pd, get_lgd, get_lifetime_pd,
    get_weighted_pd, get_weighted_lgd,
    DEFAULT_SCENARIO_WEIGHTS,
)


# ---------------------------------------------------------------------------
# Configurable assumptions
# ---------------------------------------------------------------------------

# Effective interest rates by segment (used for discounting).
# In production these come from the loan's contractual rate.
DEFAULT_EIR_BY_SEGMENT = {
    Segment.CORPORATE_REAL_ESTATE: 0.055,
    Segment.CORPORATE_TRADING:     0.060,
    Segment.CORPORATE_OIL_GAS:     0.065,
    Segment.SME:                   0.075,
    Segment.RETAIL_MORTGAGE:       0.045,
    Segment.RETAIL_PERSONAL:       0.090,
    Segment.CREDIT_CARD:           0.180,
    Segment.ISLAMIC_MURABAHA:      0.055,
}

# Maximum lifetime horizon (IFRS 9 practice: cap at 5 years)
MAX_LIFETIME_YEARS = 5


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _months_to_maturity(loan: Loan, reporting_date: date) -> int:
    """Remaining contractual life in months, capped at MAX_LIFETIME_YEARS."""
    if not loan.maturity_date:
        return 12  # default to 1 year if unknown
    months = (loan.maturity_date.year - reporting_date.year) * 12 + \
             (loan.maturity_date.month - reporting_date.month)
    months = max(1, months)
    cap = MAX_LIFETIME_YEARS * 12
    return min(months, cap)


def _discount_factor(eir: float, years: float) -> float:
    """Simple present-value discount factor."""
    return 1.0 / ((1.0 + eir) ** years)


# ---------------------------------------------------------------------------
# Core ECL for one loan
# ---------------------------------------------------------------------------

def calculate_loan_ecl(
    loan: Loan,
    staging: StagingResult,
    reporting_date: date,
    scenario_weights: Optional[dict] = None,
) -> LoanECLResult:
    """
    Calculate ECL for a single loan given its stage.
    """
    if scenario_weights is None:
        scenario_weights = DEFAULT_SCENARIO_WEIGHTS

    stage = staging.stage
    ead = loan.ead
    maturity_months = _months_to_maturity(loan, reporting_date)
    maturity_years = maturity_months / 12.0
    eir = DEFAULT_EIR_BY_SEGMENT.get(loan.segment, 0.06)

    # Weighted PD and LGD (base case, scenario-adjusted)
    pd_weighted = get_weighted_pd(loan, scenario_weights)
    lgd_weighted = get_weighted_lgd(loan, scenario_weights)

    # 12-month ECL — always calculated (Stage 1 uses it; 2 & 3 for disclosure)
    discount_12m = _discount_factor(eir, 1.0)
    ecl_12m = pd_weighted * lgd_weighted * ead * discount_12m

    # Lifetime ECL
    if stage == Stage.STAGE_3:
        # Defaulted: PD = 100%
        lifetime_pd = 1.0
    else:
        lifetime_pd = get_lifetime_pd(
        loan, int(round(maturity_years)), scenario_weights=scenario_weights
    )

    discount_lifetime = _discount_factor(eir, maturity_years)
    ecl_lifetime = lifetime_pd * lgd_weighted * ead * discount_lifetime

    # What actually goes to the provision
    if stage == Stage.STAGE_1:
        ecl_final = ecl_12m
    else:
        ecl_final = ecl_lifetime

    return LoanECLResult(
        loan_id=loan.loan_id,
        stage=stage,
        ead=ead,
        pd=lifetime_pd if stage != Stage.STAGE_1 else pd_weighted,
        lgd=lgd_weighted,
        ecl_12m=ecl_12m,
        ecl_lifetime=ecl_lifetime,
        ecl_final=ecl_final,
        discount_factor=discount_lifetime,
        maturity_months=maturity_months,
    )


# ---------------------------------------------------------------------------
# Portfolio-level ECL
# ---------------------------------------------------------------------------

def calculate_portfolio_ecl(
    portfolio,
    staging_results: list[StagingResult],
    scenario_weights: Optional[dict] = None,
) -> ECLResult:
    """
    Aggregate ECL across a portfolio.
    """
    reporting_date = portfolio.reporting_date
    result = ECLResult(
        portfolio_name=portfolio.name,
        reporting_date=reporting_date,
    )

    staging_map = {s.loan_id: s for s in staging_results}

    for loan in portfolio.loans:
        staging = staging_map.get(loan.loan_id)
        if staging is None:
            continue

        loan_result = calculate_loan_ecl(
            loan, staging, reporting_date, scenario_weights
        )
        result.loan_results.append(loan_result)

        # Aggregate by stage
        if loan_result.stage == Stage.STAGE_1:
            result.stage_1_ecl += loan_result.ecl_final
            result.stage_1_exposure += loan_result.ead
        elif loan_result.stage == Stage.STAGE_2:
            result.stage_2_ecl += loan_result.ecl_final
            result.stage_2_exposure += loan_result.ead
        elif loan_result.stage == Stage.STAGE_3:
            result.stage_3_ecl += loan_result.ecl_final
            result.stage_3_exposure += loan_result.ead

    return result


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from core.models import (
        Loan, Segment, CollateralType, FacilityType,
    )
    from core.staging import classify_loan

    reporting = date(2026, 10, 19)

    # Test loan: Corporate BB, commercial property, 5-year term
    loan = Loan(
        loan_id="ECL-001",
        segment=Segment.CORPORATE_TRADING,
        outstanding_balance=1_000_000,
        facility_type=FacilityType.TERM_LOAN,
        internal_rating="BB",
        collateral_type=CollateralType.COMMERCIAL_PROPERTY,
        collateral_value=1_500_000,
        dpd=0,
        maturity_date=date(2031, 10, 19),  # 5 years
        reporting_date=reporting,
    )

    staging = classify_loan(loan, reporting)
    result = calculate_loan_ecl(loan, staging, reporting)

    print("=" * 60)
    print("ECL CALCULATION TEST (Corporate BB, 5Y term)")
    print("=" * 60)
    print(f"Stage:              {result.stage.value}")
    print(f"EAD:                AED {result.ead:,.0f}")
    print(f"Weighted PD:        {result.pd:.4f} ({result.pd*100:.2f}%)")
    print(f"Weighted LGD:       {result.lgd:.4f} ({result.lgd*100:.2f}%)")
    print(f"12-month ECL:       AED {result.ecl_12m:,.0f}")
    print(f"Lifetime ECL:       AED {result.ecl_lifetime:,.0f}")
    print(f"ECL (final):        AED {result.ecl_final:,.0f}")
    print(f"Maturity (months):  {result.maturity_months}")

    # Test defaulted loan (Stage 3)
    print("\n" + "=" * 60)
    print("STAGE 3 TEST (defaulted, PD = 100%)")
    print("=" * 60)
    loan3 = Loan(
        loan_id="ECL-002",
        segment=Segment.CORPORATE_TRADING,
        outstanding_balance=500_000,
        internal_rating="B",
        dpd=120,
        maturity_date=date(2028, 10, 19),
        reporting_date=reporting,
    )
    staging3 = classify_loan(loan3, reporting)
    result3 = calculate_loan_ecl(loan3, staging3, reporting)
    print(f"Stage:              {result3.stage.value}")
    print(f"EAD:                AED {result3.ead:,.0f}")
    print(f"PD used:            {result3.pd:.4f} ({result3.pd*100:.2f}%)")
    print(f"LGD:                {result3.lgd:.4f}")
    print(f"ECL (final):        AED {result3.ecl_final:,.0f}")

    # Portfolio test
    print("\n" + "=" * 60)
    print("PORTFOLIO TEST (3 loans, mixed stages)")
    print("=" * 60)
    from core.models import Portfolio
    p = Portfolio(name="Test Book", jurisdiction="AE", reporting_date=reporting)
    p.add(loan)                # Stage 1
    p.add(loan3)               # Stage 3
    p.add(Loan(
        loan_id="ECL-003",
        segment=Segment.RETAIL_PERSONAL,
        outstanding_balance=50_000,
        dpd=45,
        maturity_date=date(2029, 10, 19),
        reporting_date=reporting,
    ))                         # Stage 2

    from core.staging import classify_portfolio
    stages = classify_portfolio(p)
    port_result = calculate_portfolio_ecl(p, stages)

    print(f"Stage 1 ECL:  AED {port_result.stage_1_ecl:>12,.0f}")
    print(f"Stage 2 ECL:  AED {port_result.stage_2_ecl:>12,.0f}")
    print(f"Stage 3 ECL:  AED {port_result.stage_3_ecl:>12,.0f}")
    print(f"TOTAL ECL:    AED {port_result.total_ecl():>12,.0f}")
    print(f"Stage 1+2:    AED {port_result.stage_1_2_ecl():>12,.0f}  <- used in CBUAE reconciliation")