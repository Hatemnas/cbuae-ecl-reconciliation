"""
Core data models for the ECL platform.

These are the universal objects used across all jurisdictions.
Regulatory-specific logic lives in plugins/, not here.
"""

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Optional
import uuid


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class Stage(int, Enum):
    """IFRS 9 staging."""
    STAGE_1 = 1
    STAGE_2 = 2
    STAGE_3 = 3


class Segment(str, Enum):
    """Portfolio segments."""
    CORPORATE_REAL_ESTATE = "corporate_real_estate"
    CORPORATE_TRADING = "corporate_trading"
    CORPORATE_OIL_GAS = "corporate_oil_gas"
    SME = "sme"
    RETAIL_MORTGAGE = "retail_mortgage"
    RETAIL_PERSONAL = "retail_personal"
    CREDIT_CARD = "credit_card"
    ISLAMIC_MURABAHA = "islamic_murabaha"


class CollateralType(str, Enum):
    """Collateral categories for LGD lookup."""
    NONE = "none"
    RESIDENTIAL_PROPERTY = "residential_property"
    COMMERCIAL_PROPERTY = "commercial_property"
    VEHICLE = "vehicle"
    CASH = "cash"
    GUARANTEE = "guarantee"


class FacilityType(str, Enum):
    """Facility types for EAD / CCF lookup."""
    TERM_LOAN = "term_loan"
    REVOLVING = "revolving"
    CREDIT_CARD = "credit_card"
    TRADE_FINANCE = "trade_finance"
    GUARANTEE = "guarantee"
    COMMITTED_UNDRAWN = "committed_undrawn"


class Scenario(str, Enum):
    """Macro scenarios."""
    BASE = "base"
    UPSIDE = "upside"
    DOWNSIDE = "downside"


# ---------------------------------------------------------------------------
# Loan
# ---------------------------------------------------------------------------

@dataclass
class Loan:
    """
    One loan record.

    All amounts are in the loan's native currency unless stated otherwise.
    PD/LGD/EAD inputs are optional — if not provided, the engine derives
    them from the curve tables.
    """
    # Identifiers
    loan_id: str
    segment: Segment
    currency: str = "AED"

    # Balances
    outstanding_balance: float = 0.0
    undrawn_amount: float = 0.0        # for revolving / credit card
    facility_type: FacilityType = FacilityType.TERM_LOAN

    # Dates
    origination_date: Optional[date] = None
    maturity_date: Optional[date] = None
    reporting_date: Optional[date] = None

    # Credit quality
    dpd: int = 0                        # days past due
    internal_rating: Optional[str] = None   # e.g. "BBB", "BB"
    years_in_business: Optional[float] = None   # for SME

    # Collateral
    collateral_type: CollateralType = CollateralType.NONE
    collateral_value: float = 0.0

    # Deferral history (CBUAE staging)
    deferral_count_24m: int = 0
    deferral_count_12m: int = 0

    # Overrides (if provided, engine uses these instead of curve lookup)
    pd_override: Optional[float] = None
    lgd_override: Optional[float] = None

    # Islamic finance flag
    is_islamic: bool = False

    # ------------------------------------------------------------------
    # Derived helpers
    # ------------------------------------------------------------------

    @property
    def ltv(self) -> float:
        """Loan-to-value ratio. 0 if no collateral."""
        if self.collateral_value <= 0:
            return 0.0
        return self.outstanding_balance / self.collateral_value

    @property
    def ead_undrawn_component(self) -> float:
        """EAD contribution from undrawn amounts (via CCF)."""
        from core.pd_lgd_curves import get_ccf
        return self.undrawn_amount * get_ccf(self.facility_type)

    @property
    def ead(self) -> float:
        """Total exposure at default."""
        return self.outstanding_balance + self.ead_undrawn_component

    def is_defaulted(self) -> bool:
        """Definition of default: 90+ DPD."""
        return self.dpd >= 90

    def __post_init__(self):
        if not self.loan_id:
            self.loan_id = str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Portfolio
# ---------------------------------------------------------------------------

@dataclass
class Portfolio:
    """Collection of loans for a single run."""
    name: str
    jurisdiction: str          # "AE", "SA", etc.
    reporting_date: date
    loans: list[Loan] = field(default_factory=list)

    def add(self, loan: Loan) -> None:
        self.loans.append(loan)

    def __len__(self) -> int:
        return len(self.loans)

    @property
    def total_exposure(self) -> float:
        return sum(l.outstanding_balance for l in self.loans)


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

@dataclass
class StagingResult:
    """Stage classification for one loan."""
    loan_id: str
    stage: Stage
    reason: str                 # why this stage was assigned


@dataclass
class LoanECLResult:
    """ECL calculation for one loan."""
    loan_id: str
    stage: Stage
    ead: float
    pd: float                   # weighted PD used
    lgd: float                  # weighted LGD used
    ecl_12m: float              # 12-month ECL
    ecl_lifetime: float         # lifetime ECL
    ecl_final: float            # what actually goes to the provision
    discount_factor: float = 1.0
    maturity_months: int = 12


@dataclass
class ECLResult:
    """Aggregated ECL result for a portfolio."""
    portfolio_name: str
    reporting_date: date
    loan_results: list[LoanECLResult] = field(default_factory=list)

    # Aggregates by stage
    stage_1_ecl: float = 0.0
    stage_2_ecl: float = 0.0
    stage_3_ecl: float = 0.0

    # Exposure by stage
    stage_1_exposure: float = 0.0
    stage_2_exposure: float = 0.0
    stage_3_exposure: float = 0.0

    def total_ecl(self) -> float:
        return self.stage_1_ecl + self.stage_2_ecl + self.stage_3_ecl

    def stage_1_2_ecl(self) -> float:
        """IFRS 9 Stage 1 + Stage 2 — used in CBUAE reconciliation."""
        return self.stage_1_ecl + self.stage_2_ecl


@dataclass
class ReconciliationResult:
    """
    Regulatory reconciliation output.

    For UAE: IFRS 9 Stage 1+2 vs CBUAE General Provision.
    """
    jurisdiction: str
    reporting_date: date

    ifrs9_stage_1_2_ecl: float          # IFRS 9 Stage 1 + 2 provisions
    regulatory_provision: float          # e.g. CBUAE general provision
    reserve_floor_percentage: float      # e.g. 0.015 for 1.50%
    credit_rwa: float                    # for the floor test

    # Results
    reserve_required: float = 0.0        # max(0, regulatory - IFRS 9)
    reserve_floor_amount: float = 0.0    # floor_pct * RWA
    binding_amount: float = 0.0          # which one binds

    # Audit
    rule_version: str = ""               # e.g. "CBUAE Circular 3/2024"
    notes: list[str] = field(default_factory=list)


__all__ = [
    "Stage", "Segment", "CollateralType", "FacilityType", "Scenario",
    "Loan", "Portfolio",
    "StagingResult", "LoanECLResult", "ECLResult", "ReconciliationResult",
]