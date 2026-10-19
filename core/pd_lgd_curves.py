"""
PD / LGD / CCF curve tables and lookup functions.

All curves are based on standard GCC banking practice.
These will later be moved to YAML configs so each jurisdiction
can override them, but for V1 they live here.

Units: PD and LGD returned as decimals (0.015 = 1.5%).
"""

from typing import Optional
from core.models import Segment, CollateralType, FacilityType, Scenario


# ===========================================================================
# CORPORATE PD CURVES (1-year, by internal rating)
# ===========================================================================
# Source: typical GCC bank internal rating models, calibrated to
# through-the-cycle PDs.

CORPORATE_PD_1Y = {
    "AAA": 0.0003,
    "AA":  0.0008,
    "A":   0.0020,
    "BBB": 0.0060,
    "BB":  0.0180,
    "B":   0.0500,
    "CCC": 0.1500,
    "D":   1.0000,
}

# Cumulative PD by rating and horizon (years)
# Used for lifetime ECL under Stage 2.
CORPORATE_PD_CUMULATIVE = {
    "AAA": {1: 0.0003, 3: 0.0009, 5: 0.0015},
    "AA":  {1: 0.0008, 3: 0.0024, 5: 0.0040},
    "A":   {1: 0.0020, 3: 0.0060, 5: 0.0100},
    "BBB": {1: 0.0060, 3: 0.0180, 5: 0.0300},
    "BB":  {1: 0.0180, 3: 0.0530, 5: 0.0860},
    "B":   {1: 0.0500, 3: 0.1430, 5: 0.2260},
    "CCC": {1: 0.1500, 3: 0.3860, 5: 0.5500},
    "D":   {1: 1.0000, 3: 1.0000, 5: 1.0000},
}


# ===========================================================================
# RETAIL PD CURVES (by DPD bucket)
# ===========================================================================

RETAIL_PD_BY_DPD = {
    "mortgage": {
        0:   0.005,
        30:  0.012,
        60:  0.035,
        90:  0.080,
        999: 0.250,
    },
    "personal": {
        0:   0.025,
        30:  0.050,
        60:  0.120,
        90:  0.220,
        999: 0.450,
    },
    "credit_card": {
        0:   0.040,
        30:  0.080,
        60:  0.180,
        90:  0.320,
        999: 0.550,
    },
    "auto": {
        0:   0.015,
        30:  0.035,
        60:  0.080,
        90:  0.150,
        999: 0.350,
    },
}


# ===========================================================================
# SME PD CURVES (by years in business)
# ===========================================================================

SME_PD_BY_YEARS = [
    (2,  0.065),    # < 2 years
    (5,  0.040),    # 2-5 years
    (10, 0.025),    # 5-10 years
    (999, 0.015),   # > 10 years
]


# ===========================================================================
# LGD CURVES (by collateral type and LTV bucket)
# ===========================================================================

# LTV buckets: <60%, 60-80%, 80-100%, >100%
SECURED_LGD = {
    "residential_property": [0.15, 0.25, 0.40, 0.55],
    "commercial_property":  [0.25, 0.35, 0.50, 0.65],
    "vehicle":              [0.30, 0.45, 0.60, 0.75],
    "cash":                 [0.05, 0.05, 0.05, 0.05],
    "guarantee":            [0.20, 0.30, 0.45, 0.60],
}

# Unsecured LGD (base case)
UNSECURED_LGD = {
    "corporate": 0.65,
    "retail":    0.75,
    "credit_card": 0.85,
}

# Downturn LGD adders
DOWNTURN_LGD_ADDERS = {
    "corporate": 0.10,
    "retail":    0.10,
    "credit_card": 0.05,
}


# ===========================================================================
# EAD / CCF TABLE
# ===========================================================================

CCF_TABLE = {
    FacilityType.TERM_LOAN:        1.00,
    FacilityType.REVOLVING:        0.75,
    FacilityType.CREDIT_CARD:      0.75,
    FacilityType.TRADE_FINANCE:    0.50,
    FacilityType.GUARANTEE:        0.50,
    FacilityType.COMMITTED_UNDRAWN: 0.40,
}


# ===========================================================================
# SCENARIO MULTIPLIERS
# ===========================================================================

# Applied on top of base PD / LGD to produce scenario-adjusted values.
# These are calibrated to typical UAE bank practice.
SCENARIO_MULTIPLIERS = {
    Scenario.UPSIDE:   {"pd": 0.85, "lgd": 0.90},
    Scenario.BASE:     {"pd": 1.00, "lgd": 1.00},
    Scenario.DOWNSIDE: {"pd": 1.60, "lgd": 1.15},
}

# Default scenario weights (UAE positioning, ADCB-style)
DEFAULT_SCENARIO_WEIGHTS = {
    Scenario.UPSIDE:   0.10,
    Scenario.BASE:     0.30,
    Scenario.DOWNSIDE: 0.60,
}


# ===========================================================================
# LOOKUP FUNCTIONS
# ===========================================================================

def _dpd_bucket(dpd: int) -> int:
    """Map raw DPD to a bucket key in the retail PD table."""
    if dpd == 0:
        return 0
    elif dpd < 30:
        return 0          # current
    elif dpd < 60:
        return 30
    elif dpd < 90:
        return 60
    elif dpd < 999:
        return 90
    else:
        return 999


def _ltv_bucket(ltv: float) -> int:
    """Map LTV to index into the LGD list (0-3)."""
    if ltv < 0.60:
        return 0
    elif ltv < 0.80:
        return 1
    elif ltv <= 1.00:
        return 2
    else:
        return 3


def _sme_pd_from_years(years: float) -> float:
    """SME PD lookup by years in business."""
    if years is None:
        return 0.040  # default mid-bucket
    for upper, pd in SME_PD_BY_YEARS:
        if years < upper:
            return pd
    return 0.015


def _corporate_pd_from_rating(rating: Optional[str]) -> float:
    """Corporate 1-year PD from internal rating."""
    if rating is None:
        return 0.0180  # default to BB if unknown
    return CORPORATE_PD_1Y.get(rating.upper(), 0.0180)


def get_pd(loan) -> float:
    """
    Base (1-year) PD for a loan, before scenario weighting.

    Priority:
      1. Explicit override on the loan
      2. Segment-specific lookup
    """
    if loan.pd_override is not None:
        return loan.pd_override

    seg = loan.segment

    # Corporate segments
    if seg in (Segment.CORPORATE_REAL_ESTATE,
               Segment.CORPORATE_TRADING,
               Segment.CORPORATE_OIL_GAS,
               Segment.ISLAMIC_MURABAHA):
        return _corporate_pd_from_rating(loan.internal_rating)

    # SME
    if seg == Segment.SME:
        return _sme_pd_from_years(loan.years_in_business)

    # Retail
    if seg == Segment.RETAIL_MORTGAGE:
        return RETAIL_PD_BY_DPD["mortgage"][_dpd_bucket(loan.dpd)]
    if seg == Segment.RETAIL_PERSONAL:
        return RETAIL_PD_BY_DPD["personal"][_dpd_bucket(loan.dpd)]
    if seg == Segment.CREDIT_CARD:
        return RETAIL_PD_BY_DPD["credit_card"][_dpd_bucket(loan.dpd)]

    # Fallback
    return 0.020


def get_lgd(loan) -> float:
    """
    Base LGD for a loan, before scenario weighting.
    """
    if loan.lgd_override is not None:
        return loan.lgd_override

    # Secured LGD if collateral exists
    if loan.collateral_type != CollateralType.NONE and loan.collateral_value > 0:
        key = loan.collateral_type.value
        if key in SECURED_LGD:
            idx = _ltv_bucket(loan.ltv)
            return SECURED_LGD[key][idx]

    # Unsecured — depends on segment
    if loan.segment == Segment.CREDIT_CARD:
        return UNSECURED_LGD["credit_card"]
    if loan.segment in (Segment.RETAIL_MORTGAGE, Segment.RETAIL_PERSONAL):
        return UNSECURED_LGD["retail"]
    return UNSECURED_LGD["corporate"]


def get_ccf(facility_type: FacilityType) -> float:
    """Credit Conversion Factor for undrawn amounts."""
    return CCF_TABLE.get(facility_type, 1.00)


def get_scenario_multiplier(scenario: Scenario, param: str) -> float:
    """param must be 'pd' or 'lgd'."""
    return SCENARIO_MULTIPLIERS[scenario][param]


def get_lifetime_pd(loan, horizon_years: int, scenario_weights=None) -> float:
    """
    Cumulative PD over `horizon_years` with scenario multiplier applied
    correctly to the marginal PD term structure (not double-counted).

    Corporate with rating: use the published cumulative curve, but
    re-derive marginals and apply scenario to each marginal year.

    Retail/SME: use flat-hazard survival with a decay factor to avoid
    over-punitive multi-year accumulation.
    """
    from core.scenarios import ScenarioEngine

    horizon_years = max(1, min(horizon_years, 5))

    base_pd_1y = get_pd(loan)

    engine = ScenarioEngine()
    if scenario_weights:
        engine.weights = scenario_weights
    mult = engine.weighted_pd_multiplier(loan.segment)

    # -------------------------------------------------------------
    # Corporate with rating: use marginal-based projection
    # -------------------------------------------------------------
    if loan.internal_rating and loan.internal_rating.upper() in CORPORATE_PD_CUMULATIVE:
        cum_table = CORPORATE_PD_CUMULATIVE[loan.internal_rating.upper()]
        base_cum_t = [0.0]  # year 0 = no default
        for y in range(1, horizon_years + 1):
            base_cum_t.append(cum_table.get(y, cum_table[5]))

        # Derive base marginals
        marginals = []
        for y in range(1, horizon_years + 1):
            marginals.append(base_cum_t[y] - base_cum_t[y - 1])

        # Apply scenario multiplier to each marginal, cap at 1.0
        adjusted = [min(m * mult, 1.0) for m in marginals]

        # Recombine
        survival = 1.0
        for m in adjusted:
            survival *= (1.0 - m)
        return 1.0 - survival

    # -------------------------------------------------------------
    # Retail / SME: flat hazard with decay factor
    # -------------------------------------------------------------
    adjusted_pd_1y = min(base_pd_1y * mult, 1.0)
    if adjusted_pd_1y >= 1.0:
        return 1.0

    # Decay factor: hazard declines 20% per year (survivors are better risks
    # and macro tends to mean-revert). Prevents 4-5 year compounding blowing up.
    survival = 1.0
    hazard = adjusted_pd_1y
    for _ in range(horizon_years):
        survival *= (1.0 - hazard)
        hazard *= 0.80   # 20% annual decay
    return 1.0 - survival

def get_weighted_pd(loan, scenario_weights=None) -> float:
    """Scenario-weighted 1-year PD via ScenarioEngine (relative elasticities)."""
    from core.scenarios import ScenarioEngine
    engine = ScenarioEngine()
    if scenario_weights:
        engine.weights = scenario_weights
    base_pd = get_pd(loan)
    mult = engine.weighted_pd_multiplier(loan.segment)
    return min(base_pd * mult, 1.0)


def get_weighted_lgd(loan, scenario_weights=None) -> float:
    """
    Scenario-weighted LGD.

    The downside LGD adder applies ONLY to collateralized exposures —
    unsecured exposures keep their base LGD in all scenarios because
    there is no collateral to reprice.
    """
    from core.scenarios import ScenarioEngine
    from core.models import CollateralType

    base_lgd = get_lgd(loan)

    # Unsecured — no scenario multiplier
    if loan.collateral_type == CollateralType.NONE:
        return base_lgd

    engine = ScenarioEngine()
    if scenario_weights:
        engine.weights = scenario_weights
    mult = engine.weighted_lgd_multiplier()
    return min(base_lgd * mult, 1.0)


# ---------------------------------------------------------------------------
# Self-test when run as a module
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from datetime import date
    from core.models import Loan

    # Test 1: Corporate BB loan, commercial property, LTV 66%
    loan = Loan(
        loan_id="T1",
        segment=Segment.CORPORATE_TRADING,
        outstanding_balance=1_000_000,
        collateral_type=CollateralType.COMMERCIAL_PROPERTY,
        collateral_value=1_500_000,
        internal_rating="BB",
        facility_type=FacilityType.REVOLVING,
        undrawn_amount=200_000,
    )
    print("--- Test 1: Corporate BB ---")
    print(f"PD:  {get_pd(loan):.4f}")
    print(f"LGD: {get_lgd(loan):.4f}")
    print(f"CCF: {get_ccf(loan.facility_type):.2f}")
    print(f"EAD: {loan.ead:,.0f}")
    print(f"Lifetime PD (5y): {get_lifetime_pd(loan, 5):.4f}")

    # Test 2: Retail personal loan, 45 DPD
    loan2 = Loan(
        loan_id="T2",
        segment=Segment.RETAIL_PERSONAL,
        outstanding_balance=50_000,
        dpd=45,
    )
    print("\n--- Test 2: Retail Personal 45DPD ---")
    print(f"PD:  {get_pd(loan2):.4f}")
    print(f"LGD: {get_lgd(loan2):.4f}")

    # Test 3: SME, 3 years in business
    loan3 = Loan(
        loan_id="T3",
        segment=Segment.SME,
        outstanding_balance=500_000,
        years_in_business=3,
    )
    print("\n--- Test 3: SME 3 years ---")
    print(f"PD:  {get_pd(loan3):.4f}")
    print(f"LGD: {get_lgd(loan3):.4f}")

    # Test 4: Scenario weighting
    print("\n--- Test 4: Scenario weighting (corporate BB) ---")
    print(f"Weighted PD:  {get_weighted_pd(loan, DEFAULT_SCENARIO_WEIGHTS):.4f}")
    print(f"Weighted LGD: {get_weighted_lgd(loan, DEFAULT_SCENARIO_WEIGHTS):.4f}")

    # Test 5: Credit card, 90 DPD (should hit 32% PD)
    loan5 = Loan(
        loan_id="T5",
        segment=Segment.CREDIT_CARD,
        outstanding_balance=10_000,
        dpd=90,
    )
    print("\n--- Test 5: Credit Card 90 DPD ---")
    print(f"PD:  {get_pd(loan5):.4f}")
    print(f"LGD: {get_lgd(loan5):.4f}")