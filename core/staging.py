"""
IFRS 9 staging engine with CBUAE Circular 3/2024 overrides.

Staging rules (in order of precedence):
  1. Default (90+ DPD or Stage 3 indicators) -> Stage 3
  2. CBUAE SICR triggers -> Stage 2
  3. Standard IFRS 9 SICR -> Stage 2
  4. Otherwise -> Stage 1
"""

from datetime import date, timedelta
from core.models import Loan, Stage, StagingResult


# ---------------------------------------------------------------------------
# Configurable thresholds (later move to YAML per jurisdiction)
# ---------------------------------------------------------------------------

SICR_DPD_THRESHOLD = 30          # CBUAE: 30+ DPD = SICR
DEFAULT_DPD_THRESHOLD = 90       # IFRS 9 default

# CBUAE deferral trigger
DEFERRAL_COUNT_THRESHOLD = 3
DEFERRAL_WINDOW_MONTHS = 24

# Cure period before moving from Stage 2 back to Stage 1
CURE_PERIOD_MONTHS = 12


def _months_between(d1: date, d2: date) -> int:
    """Approximate months between two dates."""
    if not d1 or not d2:
        return 0
    return (d2.year - d1.year) * 12 + (d2.month - d1.month)


def classify_loan(loan: Loan, reporting_date: date = None) -> StagingResult:
    """
    Classify one loan into Stage 1, 2, or 3.

    Priority order:
      1. Default (Stage 3) if 90+ DPD
      2. CBUAE SICR triggers (30+ DPD, 3+ deferrals in 24m) -> Stage 2
      3. Otherwise Stage 1
    """
    if reporting_date is None:
        reporting_date = loan.reporting_date or date.today()

    # --- Stage 3: Default ---
    if loan.dpd >= DEFAULT_DPD_THRESHOLD:
        return StagingResult(
            loan_id=loan.loan_id,
            stage=Stage.STAGE_3,
            reason=f"DPD {loan.dpd} >= {DEFAULT_DPD_THRESHOLD} (default)",
        )

    # --- Stage 2: CBUAE SICR triggers ---

    # Trigger A: 30+ DPD
    if loan.dpd >= SICR_DPD_THRESHOLD:
        return StagingResult(
            loan_id=loan.loan_id,
            stage=Stage.STAGE_2,
            reason=f"CBUAE SICR: DPD {loan.dpd} >= {SICR_DPD_THRESHOLD}",
        )

    # Trigger B: 3+ deferrals in 24 months (wholesale / SME only)
    if loan.deferral_count_24m >= DEFERRAL_COUNT_THRESHOLD:
        return StagingResult(
            loan_id=loan.loan_id,
            stage=Stage.STAGE_2,
            reason=(
                f"CBUAE SICR: {loan.deferral_count_24m} deferrals "
                f"in {DEFERRAL_WINDOW_MONTHS} months"
            ),
        )

    # Trigger C: watchlist / rating downgrade (future extension point)
    # (Placeholder — could check internal_rating == "B" or below)

    # --- Stage 1: Performing ---
    return StagingResult(
        loan_id=loan.loan_id,
        stage=Stage.STAGE_1,
        reason="Performing — no SICR indicators",
    )


def classify_portfolio(portfolio, reporting_date: date = None) -> list[StagingResult]:
    """Classify all loans in a portfolio."""
    if reporting_date is None:
        reporting_date = portfolio.reporting_date
    return [classify_loan(loan, reporting_date) for loan in portfolio.loans]


def apply_cure_period(previous_stage: Stage, current_dpd: int,
                      months_since_improvement: int) -> Stage:
    """
    CBUAE cure period: Stage 3 -> Stage 2 -> Stage 1.
    Cannot skip Stage 2 on the way up.

    Called externally when a loan's DPD has improved; returns the stage
    after applying cure rules.
    """
    if previous_stage == Stage.STAGE_3:
        if current_dpd < DEFAULT_DPD_THRESHOLD:
            return Stage.STAGE_2  # must pass through Stage 2
    if previous_stage == Stage.STAGE_2:
        if current_dpd < SICR_DPD_THRESHOLD and months_since_improvement >= CURE_PERIOD_MONTHS:
            return Stage.STAGE_1
    return previous_stage


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from core.models import Loan, Segment

    reporting = date(2026, 10, 19)

    cases = [
        ("Performing corporate",        Loan(loan_id="A", segment=Segment.CORPORATE_TRADING, outstanding_balance=1_000_000, dpd=0)),
        ("Corporate 15 DPD",            Loan(loan_id="B", segment=Segment.CORPORATE_TRADING, outstanding_balance=1_000_000, dpd=15)),
        ("Corporate 35 DPD (SICR)",     Loan(loan_id="C", segment=Segment.CORPORATE_TRADING, outstanding_balance=1_000_000, dpd=35)),
        ("Corporate 95 DPD (default)",  Loan(loan_id="D", segment=Segment.CORPORATE_TRADING, outstanding_balance=1_000_000, dpd=95)),
        ("SME with 3 deferrals",        Loan(loan_id="E", segment=Segment.SME, outstanding_balance=500_000, dpd=0, deferral_count_24m=3)),
        ("SME with 2 deferrals",        Loan(loan_id="F", segment=Segment.SME, outstanding_balance=500_000, dpd=0, deferral_count_24m=2)),
        ("Retail 45 DPD",               Loan(loan_id="G", segment=Segment.RETAIL_PERSONAL, outstanding_balance=50_000, dpd=45)),
        ("Credit card 90 DPD",          Loan(loan_id="H", segment=Segment.CREDIT_CARD, outstanding_balance=10_000, dpd=90)),
    ]

    print("=" * 60)
    print("STAGING TEST")
    print("=" * 60)
    for label, loan in cases:
        result = classify_loan(loan, reporting)
        print(f"{label:<32} -> Stage {result.stage.value}   ({result.reason})")

    print("\n" + "=" * 60)
    print("CURE PERIOD TEST")
    print("=" * 60)
    print("Stage 3 -> 2 when DPD recovers:",
          apply_cure_period(Stage.STAGE_3, current_dpd=50, months_since_improvement=0).value)
    print("Stage 2 -> 2 when DPD < 30 but < 12 months:",
          apply_cure_period(Stage.STAGE_2, current_dpd=0, months_since_improvement=6).value)
    print("Stage 2 -> 1 when DPD < 30 and >= 12 months:",
          apply_cure_period(Stage.STAGE_2, current_dpd=0, months_since_improvement=12).value)