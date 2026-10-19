"""
Demo: full ECL + CBUAE reconciliation on the synthetic portfolio.

Run from the project root:
    python run_demo.py
"""

from datetime import date
from data.generator import generate_portfolio
from core.engine import run_ecl


def main():
    print("=" * 72)
    print("FULL PORTFOLIO — IFRS 9 ECL + CBUAE RECONCILIATION")
    print("=" * 72)

    # 1. Generate the synthetic portfolio
    portfolio = generate_portfolio(seed=42)
    print(f"\nPortfolio:       {portfolio.name}")
    print(f"Loans:           {len(portfolio):,}")
    print(f"Total exposure:  AED {portfolio.total_exposure:,.0f}")
    print(f"Reporting date:  {portfolio.reporting_date}")

    # 2. Run the full pipeline
    result = run_ecl(portfolio, jurisdiction="AE", verbose=True)

    # 3. Print ECL summary
    ecl = result["ecl"]
    print("\n" + "=" * 72)
    print("IFRS 9 ECL SUMMARY")
    print("=" * 72)
    print(f"\n{'Item':<45} {'Exposure (AED)':>18} {'ECL (AED)':>15}")
    print("-" * 80)
    print(f"{'Stage 1 (12-month ECL)':<45} {ecl.stage_1_exposure:>18,.0f} {ecl.stage_1_ecl:>15,.0f}")
    print(f"{'Stage 2 (lifetime ECL)':<45} {ecl.stage_2_exposure:>18,.0f} {ecl.stage_2_ecl:>15,.0f}")
    print(f"{'Stage 3 (credit-impaired)':<45} {ecl.stage_3_exposure:>18,.0f} {ecl.stage_3_ecl:>15,.0f}")
    print("-" * 80)
    total_exp = ecl.stage_1_exposure + ecl.stage_2_exposure + ecl.stage_3_exposure
    print(f"{'TOTAL':<45} {total_exp:>18,.0f} {ecl.total_ecl():>15,.0f}")

    # 4. Print CBUAE reconciliation
    rec = result["reconciliation"]
    if rec is None:
        print("\n⚠️  No reconciliation (plugin not loaded)")
        return

    print("\n" + "=" * 72)
    print(f"CBUAE CIRCULAR 3/2024 — IMPAIRMENT RESERVE RECONCILIATION")
    print(f"Rule version: {rec.rule_version}")
    print("=" * 72)
    print(f"\n{'Item':<55} {'AED':>15}")
    print("-" * 72)
    print(f"{'Credit RWA (Basel III Standardized)':<55} {rec.credit_rwa:>15,.0f}")
    print(f"{'CBUAE General Provision (1.50% x RWA)':<55} {rec.regulatory_provision:>15,.0f}")
    print(f"{'IFRS 9 Stage 1+2 Provisions':<55} {rec.ifrs9_stage_1_2_ecl:>15,.0f}")
    print("-" * 72)
    print(f"{'Impairment Reserve Required':<55} {rec.reserve_required:>15,.0f}")
    print()

    # 5. Journal entry
    if rec.reserve_required > 0:
        print("Journal entry (required):")
        print(f"  Dr. Retained Earnings                        {rec.reserve_required:>15,.0f}")
        print(f"    Cr. Non-Distributable Impairment Reserve   {rec.reserve_required:>15,.0f}")
    else:
        print("No impairment reserve required — IFRS 9 provisions exceed CBUAE floor.")
        print(f"  (IFRS 9 Stage 1+2 = AED {rec.ifrs9_stage_1_2_ecl:,.0f} exceeds")
        print(f"   CBUAE GP = AED {rec.regulatory_provision:,.0f})")

    print("\n" + "=" * 72)
    print("AUDIT NOTES")
    print("=" * 72)
    for note in rec.notes:
        print(f"  - {note}")


if __name__ == "__main__":
    main()