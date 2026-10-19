"""
Engine orchestrator.

One entry point: run_ecl(portfolio, jurisdiction, scenario_weights).

Pipeline:
  1. Classify stages (IFRS 9 + jurisdiction overrides)
  2. Compute ECL per loan (PD × LGD × EAD × discount)
  3. Aggregate to portfolio level
  4. Hand back an ECLResult ready for the regulatory plugin
"""

from datetime import date
from typing import Optional

from core.models import (
    Portfolio, ECLResult, StagingResult, ReconciliationResult,
)
from core.staging import classify_portfolio
from core.ecl_calculator import calculate_portfolio_ecl
from core.scenarios import ScenarioEngine, DEFAULT_SCENARIO_WEIGHTS


def run_ecl(
    portfolio: Portfolio,
    jurisdiction: str = "AE",
    scenario_weights: Optional[dict] = None,
    rwa: Optional[float] = None,
    verbose: bool = True,
) -> dict:
    """
    Run the full ECL pipeline.

    Returns a dict with:
      - 'staging':     list[StagingResult]
      - 'ecl':         ECLResult
      - 'reconciliation': ReconciliationResult (if a plugin is available)
      - 'scenario_engine': ScenarioEngine (for inspection)
    """
    if verbose:
        print(f"Running ECL for {portfolio.name} "
              f"({len(portfolio)} loans, jurisdiction={jurisdiction})")

    # 1. Scenario engine (weights overrideable per client)
    engine = ScenarioEngine()
    if scenario_weights:
        engine.weights = scenario_weights
    engine.validate_weights()

    # 2. Staging
    staging_results = classify_portfolio(portfolio)
    if verbose:
        s1 = sum(1 for s in staging_results if s.stage.value == 1)
        s2 = sum(1 for s in staging_results if s.stage.value == 2)
        s3 = sum(1 for s in staging_results if s.stage.value == 3)
        print(f"  Staging: Stage1={s1}, Stage2={s2}, Stage3={s3}")

    # 3. ECL
    ecl_result = calculate_portfolio_ecl(
        portfolio, staging_results, scenario_weights=engine.weights
    )
    if verbose:
        print(f"  ECL: total={ecl_result.total_ecl():,.0f}, "
              f"Stage1+2={ecl_result.stage_1_2_ecl():,.0f}")

    # 4. Regulatory plugin (if available for this jurisdiction)
    # 4. Regulatory plugin (if available for this jurisdiction)
    reconciliation = None
    try:
        plugin = _load_plugin(jurisdiction)
        if plugin is not None:
            # Plugin computes Credit RWA internally from loan data.
            # No need to pass rwa externally.
            reconciliation = plugin.reconcile(
                ecl_result=ecl_result,
                loans=portfolio.loans,
                reporting_date=portfolio.reporting_date,
            )
            if verbose:
                print(f"  Reconciliation ({jurisdiction}): "
                      f"reserve required = {reconciliation.reserve_required:,.0f}")
    except ImportError:
        if verbose:
            print(f"  No plugin found for jurisdiction '{jurisdiction}' — skipping")

    return {
        "staging": staging_results,
        "ecl": ecl_result,
        "reconciliation": reconciliation,
        "scenario_engine": engine,
    }


def _load_plugin(jurisdiction: str):
    """
    Dynamic plugin loader.

    Adding a new jurisdiction = add a folder under plugins/ with a
    plugin.py that exposes a `PLUGIN` class and `load(rules_path)` function.
    """
    import importlib

    mapping = {
        "AE": "plugins.cbuae.plugin",
        "SA": "plugins.sama.plugin",   # placeholder for KSA
    }
    module_path = mapping.get(jurisdiction.upper())
    if not module_path:
        return None

    try:
        module = importlib.import_module(module_path)
    except ImportError:
        return None

    return module.load_default()


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from datetime import date
    from core.models import (
        Loan, Portfolio, Segment, CollateralType, FacilityType,
    )

    reporting = date(2026, 10, 19)

    # Build a small mixed portfolio
    p = Portfolio(name="Batch-6 Test Book", jurisdiction="AE", reporting_date=reporting)

    p.add(Loan(
        loan_id="L001", segment=Segment.CORPORATE_TRADING,
        outstanding_balance=5_000_000, internal_rating="BBB",
        collateral_type=CollateralType.COMMERCIAL_PROPERTY,
        collateral_value=7_000_000,
        facility_type=FacilityType.TERM_LOAN,
        dpd=0, maturity_date=date(2031, 10, 19),
        reporting_date=reporting,
    ))
    p.add(Loan(
        loan_id="L002", segment=Segment.CORPORATE_OIL_GAS,
        outstanding_balance=3_000_000, internal_rating="BB",
        dpd=45, maturity_date=date(2029, 10, 19),
        reporting_date=reporting,
    ))
    p.add(Loan(
        loan_id="L003", segment=Segment.RETAIL_MORTGAGE,
        outstanding_balance=1_200_000,
        collateral_type=CollateralType.RESIDENTIAL_PROPERTY,
        collateral_value=2_000_000,
        dpd=0, maturity_date=date(2046, 10, 19),
        reporting_date=reporting,
    ))
    p.add(Loan(
        loan_id="L004", segment=Segment.CREDIT_CARD,
        outstanding_balance=15_000, undrawn_amount=35_000,
        facility_type=FacilityType.CREDIT_CARD,
        dpd=120, maturity_date=date(2027, 10, 19),
        reporting_date=reporting,
    ))
    p.add(Loan(
        loan_id="L005", segment=Segment.SME,
        outstanding_balance=800_000, years_in_business=3,
        deferral_count_24m=3,
        dpd=0, maturity_date=date(2030, 10, 19),
        reporting_date=reporting,
    ))

    result = run_ecl(p, jurisdiction="AE", rwa=8_000_000)

    print("\n" + "=" * 72)
    print("RESULTS")
    print("=" * 72)
    ecl = result["ecl"]
    print(f"Stage 1 ECL:  {ecl.stage_1_ecl:>15,.2f}")
    print(f"Stage 2 ECL:  {ecl.stage_2_ecl:>15,.2f}")
    print(f"Stage 3 ECL:  {ecl.stage_3_ecl:>15,.2f}")
    print(f"TOTAL ECL:    {ecl.total_ecl():>15,.2f}")
    print(f"Stage 1+2:    {ecl.stage_1_2_ecl():>15,.2f}   <- reconciliation input")

    print("\nPer-loan breakdown:")
    print(f"{'Loan':<6} {'Stage':<6} {'EAD':>12} {'PD':>7} {'LGD':>6} {'ECL':>14}")
    print("-" * 60)
    for r in ecl.loan_results:
        print(
            f"{r.loan_id:<6} {r.stage.value:<6} "
            f"{r.ead:>12,.0f} {r.pd*100:>6.2f}% "
            f"{r.lgd*100:>5.1f}% {r.ecl_final:>14,.0f}"
        )