"""
CBUAE (Central Bank of the UAE) reconciliation plugin.

Implements Circular 3/2024 — Impairment Reserve rules.

Computes:
  1. Credit RWA per Basel III standardized risk weights
  2. CBUAE general provision (1.50% of Credit RWA)
  3. Impairment reserve = max(0, CBUAE GP − IFRS 9 Stage 1+2)
  4. Audit-trail output matching NBQ / Bank of Sharjah disclosures

Usage:
    from plugins.cbuae.plugin import load_default
    plugin = load_default()
    rec = plugin.reconcile(ecl_result, loans, reporting_date)
"""

from datetime import date
from pathlib import Path
from typing import Optional

import yaml

from core.models import (
    ECLResult, ReconciliationResult,
    Segment, CollateralType, Loan,
)
from plugins.base import RegulatoryPlugin


# ---------------------------------------------------------------------------
# Plugin implementation
# ---------------------------------------------------------------------------

class CBUAEPlugin(RegulatoryPlugin):
    """CBUAE Circular 3/2024 reconciliation."""

    def __init__(self, rules: dict):
        self.rules = rules
        self._risk_weights = rules["risk_weights"]
        self._floor_pct = rules["reserve_floor"]["percentage"]
        self._version = rules["rule_version"]

    # ------------------------------------------------------------------
    # Metadata
    # ------------------------------------------------------------------

    @property
    def jurisdiction_code(self) -> str:
        return self.rules["jurisdiction"]

    @property
    def regulator_name(self) -> str:
        return self.rules["regulator"]

    @property
    def rule_version(self) -> str:
        return self._version

    # ------------------------------------------------------------------
    # Credit RWA calculation
    # ------------------------------------------------------------------

    def _risk_weight_for_loan(self, loan: Loan) -> float:
        """Basel III standardized risk weight for a single loan."""
        seg = loan.segment

        # Residential mortgage — by LTV
        if seg == Segment.RETAIL_MORTGAGE:
            weights = self._risk_weights["residential_mortgage"]
            if loan.collateral_type == CollateralType.RESIDENTIAL_PROPERTY and loan.collateral_value > 0:
                ltv = loan.outstanding_balance / loan.collateral_value
                return weights["ltv_le_80"] if ltv <= 0.80 else weights["ltv_gt_80"]
            return weights["ltv_gt_80"]  # unsecured mortgage = high weight

        # SME
        if seg == Segment.SME:
            return self._risk_weights["sme"]

        # Retail personal
        if seg == Segment.RETAIL_PERSONAL:
            return self._risk_weights["retail_personal"]

        # Credit cards
        if seg == Segment.CREDIT_CARD:
            return self._risk_weights["credit_card"]

        # Corporate and Islamic — by internal rating
        if seg in (
            Segment.CORPORATE_REAL_ESTATE,
            Segment.CORPORATE_TRADING,
            Segment.CORPORATE_OIL_GAS,
            Segment.ISLAMIC_MURABAHA,
        ):
            rating = (loan.internal_rating or "unrated").upper()
            table = self._risk_weights["corporate"]
            return table.get(rating, table["unrated"])

        # Fallback
        return 1.00

    def calculate_credit_rwa(self, loans: list) -> tuple[float, list[dict]]:
        """
        Credit RWA = Σ(EAD × risk_weight) per Basel III standardized approach.

        Note: uses EAD (drawn + undrawn via CCF), not just outstanding balance.
        """
        total_rwa = 0.0
        breakdown = []

        for loan in loans:
            rw = self._risk_weight_for_loan(loan)
            ead = loan.ead  # includes undrawn × CCF
            rwa = ead * rw
            total_rwa += rwa
            breakdown.append({
                "loan_id": loan.loan_id,
                "segment": loan.segment.value,
                "rating": loan.internal_rating or "-",
                "ead": ead,
                "risk_weight": rw,
                "rwa": rwa,
            })

        return total_rwa, breakdown

    # ------------------------------------------------------------------
    # Regulatory provision
    # ------------------------------------------------------------------

    def calculate_regulatory_provision(
        self,
        credit_rwa: float,
        ecl_result: Optional[ECLResult] = None,
    ) -> float:
        """
        CBUAE general provision = 1.50% × Credit RWA.

        (This is the floor. Some banks voluntarily hold more, but the
        regulatory minimum is what triggers the impairment reserve.)
        """
        return credit_rwa * self._floor_pct

    # ------------------------------------------------------------------
    # Full reconciliation
    # ------------------------------------------------------------------

    def reconcile(
        self,
        ecl_result: ECLResult,
        loans: list,
        reporting_date: date,
    ) -> ReconciliationResult:
        """
        Full CBUAE Circular 3/2024 reconciliation.

        Steps:
          1. Compute Credit RWA
          2. Compute CBUAE general provision (floor)
          3. Compare to IFRS 9 Stage 1+2
          4. Calculate impairment reserve = max(0, CBUAE GP − IFRS 9 Stage 1+2)
          5. Return ReconciliationResult with audit notes
        """
        # 1. Credit RWA
        credit_rwa, rwa_breakdown = self.calculate_credit_rwa(loans)

        # 2. CBUAE general provision
        cbuae_gp = self.calculate_regulatory_provision(credit_rwa)

        # 3. IFRS 9 Stage 1 + 2 provisions
        ifrs9_s1s2 = ecl_result.stage_1_2_ecl()

        # 4. Impairment reserve = max(0, CBUAE GP − IFRS 9 Stage 1+2)
        reserve = max(0.0, cbuae_gp - ifrs9_s1s2)

        # 5. Build result
        result = ReconciliationResult(
            jurisdiction=self.jurisdiction_code,
            reporting_date=reporting_date,
            ifrs9_stage_1_2_ecl=ifrs9_s1s2,
            regulatory_provision=cbuae_gp,
            reserve_floor_percentage=self._floor_pct,
            credit_rwa=credit_rwa,
            reserve_required=reserve,
            reserve_floor_amount=cbuae_gp,
            binding_amount=max(cbuae_gp, ifrs9_s1s2),
            rule_version=self._version,
        )

        # Audit notes
        result.notes = [
            f"Rule: {self.regulator_name} {self._version}",
            f"Credit RWA: AED {credit_rwa:,.0f}",
            f"CBUAE GP (1.50% × RWA): AED {cbuae_gp:,.0f}",
            f"IFRS 9 Stage 1+2: AED {ifrs9_s1s2:,.0f}",
            f"Impairment reserve: AED {reserve:,.0f}",
        ]

        return result


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

def load_default() -> CBUAEPlugin:
    """Load the default CBUAE plugin with rules from rules.yaml."""
    rules_path = Path(__file__).parent / "rules.yaml"
    with rules_path.open("r", encoding="utf-8") as f:
        rules = yaml.safe_load(f)
    return CBUAEPlugin(rules)


def load_from_path(rules_path: Path) -> CBUAEPlugin:
    """Load CBUAE plugin with a custom rules.yaml (for scenario testing)."""
    with rules_path.open("r", encoding="utf-8") as f:
        rules = yaml.safe_load(f)
    return CBUAEPlugin(rules)


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from core.models import Loan, ECLResult, Segment, CollateralType, FacilityType

    plugin = load_default()

    print("=" * 72)
    print(f"PLUGIN: {plugin.regulator_name} {plugin.rule_version}")
    print("=" * 72)

    # Test 1: Risk weights per segment
    print("\nRisk weights (sample):")
    test_loans = [
        Loan(loan_id="T1", segment=Segment.RETAIL_MORTGAGE,
             outstanding_balance=1_000_000,
             collateral_type=CollateralType.RESIDENTIAL_PROPERTY,
             collateral_value=1_500_000),  # LTV 67% -> 35%
        Loan(loan_id="T2", segment=Segment.CORPORATE_TRADING,
             outstanding_balance=2_000_000, internal_rating="BBB"),  # 75%
        Loan(loan_id="T3", segment=Segment.CORPORATE_TRADING,
             outstanding_balance=2_000_000, internal_rating="BB"),   # 100%
        Loan(loan_id="T4", segment=Segment.SME,
             outstanding_balance=500_000),                            # 85%
        Loan(loan_id="T5", segment=Segment.CREDIT_CARD,
             outstanding_balance=50_000),                             # 75%
    ]
    for t in test_loans:
        rw = plugin._risk_weight_for_loan(t)
        print(f"  {t.loan_id}: {t.segment.value:<25} -> {rw:.0%}")

    # Test 2: RWA computation
    total_rwa, breakdown = plugin.calculate_credit_rwa(test_loans)
    print(f"\nTotal RWA: AED {total_rwa:,.0f}")

    # Test 3: CBUAE floor
    cbuae_gp = plugin.calculate_regulatory_provision(total_rwa)
    print(f"CBUAE GP (1.50%): AED {cbuae_gp:,.0f}")

    # Test 4: Full reconciliation with mock ECLResult
    print("\n" + "=" * 72)
    print("RECONCILIATION TEST (mock ECLResult)")
    print("=" * 72)
    ecl = ECLResult(
        portfolio_name="Test",
        reporting_date=date(2026, 10, 19),
        stage_1_ecl=200_000,
        stage_2_ecl=400_000,
        stage_3_ecl=1_000_000,
    )
    rec = plugin.reconcile(ecl, test_loans, date(2026, 10, 19))

    print(f"\n  {'Item':<50} {'AED':>15}")
    print("  " + "-" * 66)
    print(f"  {'Credit RWA':<50} {rec.credit_rwa:>15,.0f}")
    print(f"  {'CBUAE General Provision (1.50% x RWA)':<50} {rec.regulatory_provision:>15,.0f}")
    print(f"  {'IFRS 9 Stage 1+2':<50} {rec.ifrs9_stage_1_2_ecl:>15,.0f}")
    print("  " + "-" * 66)
    print(f"  {'Impairment Reserve Required':<50} {rec.reserve_required:>15,.0f}")

    print(f"\n  Journal entry:")
    print(f"    Dr. Retained Earnings                        {rec.reserve_required:>15,.0f}")
    print(f"      Cr. Non-Distributable Impairment Reserve   {rec.reserve_required:>15,.0f}")