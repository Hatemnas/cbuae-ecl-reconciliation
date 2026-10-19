"""
Synthetic UAE bank portfolio generator.

Produces a realistic ~AED 12.7B book across 8 segments (including Islamic
Murabaha), suitable for demoing the ECL + CBUAE reconciliation tool.

Design principles:
  - Reproducible (seeded random)
  - Realistic distributions matching UAE mid-tier bank disclosures
  - Segment-specific DPD stress (corporates get more, mortgages get less)
  - Per-segment cap on default rate to prevent Stage 3 overshoot
  - Covers all asset classes a UAE bank holds
  - Islamic Murabaha at ~20% of book

Usage:
    python -m data.generator                    # default seed=42
    python -m data.generator --seed 123 --out data/portfolio_123.csv
"""

import argparse
import csv
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from core.models import (
    Loan, Portfolio, Segment, CollateralType, FacilityType,
)


# ---------------------------------------------------------------------------
# Segment configuration
# ---------------------------------------------------------------------------
# Target exposure and loan count per segment for a mid-tier UAE bank.
# Total ≈ AED 12.7B. Segment totals are jittered ±3% at generation time.

SEGMENT_CONFIG = [
    # (segment, target_exposure_aed, loan_count, is_islamic)
    (Segment.CORPORATE_REAL_ESTATE,  2_200_000_000,   45, False),
    (Segment.CORPORATE_TRADING,      1_800_000_000,  120, False),
    (Segment.CORPORATE_OIL_GAS,      1_200_000_000,   30, False),
    (Segment.SME,                    1_200_000_000,  400, False),
    (Segment.RETAIL_MORTGAGE,        3_000_000_000, 1200, False),
    (Segment.RETAIL_PERSONAL,          600_000_000, 2500, False),
    (Segment.CREDIT_CARD,              200_000_000, 4000, False),
    (Segment.ISLAMIC_MURABAHA,       2_500_000_000,  300, True),
]


# ---------------------------------------------------------------------------
# Rating distribution (corporate segments)
# ---------------------------------------------------------------------------

CORPORATE_RATING_WEIGHTS = {
    "AAA": 0.01,
    "AA":  0.04,
    "A":   0.15,
    "BBB": 0.35,
    "BB":  0.30,
    "B":   0.12,
    "CCC": 0.03,
}


# ---------------------------------------------------------------------------
# Base DPD distribution (portfolio-wide, before segment multiplier)
# ---------------------------------------------------------------------------
# Calibrated to published UAE mid-tier bank disclosures.
# Stage 3 ≈ 5% by count, Stage 2 ≈ 11% by count (before segment tilt).

DPD_BUCKETS = [
    (0,   0,   0.76),   # current
    (1,   29,  0.08),   # early arrears
    (30,  59,  0.06),   # SICR trigger (Stage 2)
    (60,  89,  0.05),   # deep SICR (Stage 2)
    (90,  180, 0.05),   # default (Stage 3)
]


# ---------------------------------------------------------------------------
# Segment-specific DPD multipliers
# ---------------------------------------------------------------------------
# Applied to the arrears buckets. Corporates get more stress (larger loans,
# more monitoring, more credit migration). Retail mortgage gets less.

SEGMENT_DPD_MULTIPLIERS = {
    Segment.CORPORATE_REAL_ESTATE: 1.4,
    Segment.CORPORATE_TRADING:     1.2,
    Segment.CORPORATE_OIL_GAS:     1.3,
    Segment.SME:                   1.4,
    Segment.ISLAMIC_MURABAHA:      1.1,
    Segment.RETAIL_MORTGAGE:       0.7,
    Segment.RETAIL_PERSONAL:       0.9,
    Segment.CREDIT_CARD:           1.0,
}

# Caps: no segment may have more than these fractions in arrears or default
MAX_ARREARS_FRACTION = 0.60
MAX_DEFAULT_FRACTION_PER_SEGMENT = 0.06


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _weighted_choice(rng: random.Random, weights: dict) -> str:
    """Pick a key from a {key: weight} dict."""
    total = sum(weights.values())
    r = rng.random() * total
    acc = 0.0
    for k, w in weights.items():
        acc += w
        if r <= acc:
            return k
    return list(weights.keys())[-1]


def _sample_dpd(rng: random.Random, segment: Segment) -> int:
    """
    Sample a DPD value for a loan, applying the segment-specific multiplier
    to the arrears buckets.

    Steps:
      1. Multiply each arrears bucket by the segment multiplier.
      2. Cap the default bucket per segment.
      3. Cap the total arrears fraction portfolio-wide.
      4. Current bucket absorbs the remainder.
    """
    mult = SEGMENT_DPD_MULTIPLIERS.get(segment, 1.0)

    # Step 1: apply multiplier to arrears buckets
    adjusted_arrears = []
    for low, high, weight in DPD_BUCKETS:
        if low == 0 and high == 0:
            continue
        adjusted_arrears.append((low, high, weight * mult))

    # Step 2: cap the default (90+) bucket per segment
    if adjusted_arrears and adjusted_arrears[-1][0] >= 90:
        last_lo, last_hi, last_w = adjusted_arrears[-1]
        if last_w > MAX_DEFAULT_FRACTION_PER_SEGMENT:
            overflow = last_w - MAX_DEFAULT_FRACTION_PER_SEGMENT
            # Distribute overflow to 30-59 and 60-89 (Stage 2 buckets)
            adjusted_arrears[-1] = (last_lo, last_hi, MAX_DEFAULT_FRACTION_PER_SEGMENT)
            if len(adjusted_arrears) >= 3:
                share = overflow / 2.0
                lo2, hi2, w2 = adjusted_arrears[-3]  # 30-59
                lo3, hi3, w3 = adjusted_arrears[-2]  # 60-89
                adjusted_arrears[-3] = (lo2, hi2, w2 + share)
                adjusted_arrears[-2] = (lo3, hi3, w3 + share)
            elif len(adjusted_arrears) >= 2:
                lo2, hi2, w2 = adjusted_arrears[-2]
                adjusted_arrears[-2] = (lo2, hi2, w2 + overflow)

    # Step 3: cap the total arrears fraction
    arrears_total = sum(w for _, _, w in adjusted_arrears)
    if arrears_total > MAX_ARREARS_FRACTION:
        scale = MAX_ARREARS_FRACTION / arrears_total
        adjusted_arrears = [(lo, hi, w * scale) for lo, hi, w in adjusted_arrears]
        arrears_total = MAX_ARREARS_FRACTION

    # Step 4: current bucket absorbs the remainder
    current_weight = 1.0 - arrears_total
    full_buckets = [(0, 0, current_weight)] + adjusted_arrears

    # Sample
    r = rng.random()
    acc = 0.0
    for low, high, weight in full_buckets:
        acc += weight
        if r <= acc:
            if low == high:
                return low
            return rng.randint(low, high)
    return 0


def _sample_years_in_business(rng: random.Random) -> float:
    """SME: years in business distribution (weighted toward 3-10)."""
    roll = rng.random()
    if roll < 0.20:
        return rng.uniform(0.5, 2)
    if roll < 0.55:
        return rng.uniform(2, 5)
    if roll < 0.85:
        return rng.uniform(5, 10)
    return rng.uniform(10, 25)


def _sample_maturity(
    rng: random.Random,
    segment: Segment,
    origination: date,
) -> date:
    """Sample a maturity date based on segment tenure."""
    tenure_years = {
        Segment.CORPORATE_REAL_ESTATE: rng.uniform(5, 12),
        Segment.CORPORATE_TRADING:     rng.uniform(1, 5),
        Segment.CORPORATE_OIL_GAS:     rng.uniform(3, 8),
        Segment.SME:                   rng.uniform(2, 7),
        Segment.RETAIL_MORTGAGE:       rng.uniform(15, 25),
        Segment.RETAIL_PERSONAL:       rng.uniform(2, 6),
        Segment.CREDIT_CARD:           rng.uniform(1, 3),
        Segment.ISLAMIC_MURABAHA:      rng.uniform(3, 8),
    }[segment]
    return origination + timedelta(days=int(tenure_years * 365))


def _sample_collateral(
    rng: random.Random,
    segment: Segment,
    exposure: float,
) -> tuple[CollateralType, float]:
    """Sample collateral type + value."""
    if segment == Segment.RETAIL_MORTGAGE:
        if rng.random() < 0.98:
            ltv = rng.uniform(0.50, 0.85)
            return CollateralType.RESIDENTIAL_PROPERTY, exposure / ltv
        return CollateralType.NONE, 0.0

    if segment == Segment.CORPORATE_REAL_ESTATE:
        if rng.random() < 0.85:
            ltv = rng.uniform(0.55, 0.80)
            return CollateralType.COMMERCIAL_PROPERTY, exposure / ltv
        if rng.random() < 0.5:
            return CollateralType.GUARANTEE, exposure * rng.uniform(1.0, 1.3)
        return CollateralType.NONE, 0.0

    if segment == Segment.CORPORATE_TRADING:
        roll = rng.random()
        if roll < 0.40:
            ltv = rng.uniform(0.60, 0.85)
            return CollateralType.COMMERCIAL_PROPERTY, exposure / ltv
        if roll < 0.55:
            return CollateralType.CASH, exposure * rng.uniform(1.0, 1.5)
        if roll < 0.60:
            return CollateralType.GUARANTEE, exposure * rng.uniform(1.0, 1.5)
        return CollateralType.NONE, 0.0

    if segment == Segment.CORPORATE_OIL_GAS:
        if rng.random() < 0.45:
            return CollateralType.CASH, exposure * rng.uniform(1.0, 1.2)
        return CollateralType.NONE, 0.0

    if segment == Segment.SME:
        if rng.random() < 0.30:
            ltv = rng.uniform(0.65, 0.90)
            return CollateralType.COMMERCIAL_PROPERTY, exposure / ltv
        if rng.random() < 0.05:
            return CollateralType.VEHICLE, exposure / rng.uniform(0.55, 0.75)
        return CollateralType.NONE, 0.0

    if segment == Segment.ISLAMIC_MURABAHA:
        if rng.random() < 0.40:
            ltv = rng.uniform(0.60, 0.85)
            return CollateralType.COMMERCIAL_PROPERTY, exposure / ltv
        if rng.random() < 0.15:
            return CollateralType.CASH, exposure * rng.uniform(1.0, 1.3)
        return CollateralType.NONE, 0.0

    return CollateralType.NONE, 0.0


def _sample_facility(
    rng: random.Random,
    segment: Segment,
) -> tuple[FacilityType, float]:
    """Sample facility type + undrawn amount as fraction of exposure."""
    if segment == Segment.CREDIT_CARD:
        return FacilityType.CREDIT_CARD, rng.uniform(1.5, 3.0)

    if segment == Segment.CORPORATE_TRADING:
        roll = rng.random()
        if roll < 0.60:
            return FacilityType.REVOLVING, rng.uniform(0.2, 0.5)
        if roll < 0.75:
            return FacilityType.TRADE_FINANCE, rng.uniform(0.1, 0.4)
        return FacilityType.TERM_LOAN, 0.0

    if segment == Segment.SME:
        roll = rng.random()
        if roll < 0.50:
            return FacilityType.REVOLVING, rng.uniform(0.2, 0.6)
        if roll < 0.65:
            return FacilityType.COMMITTED_UNDRAWN, rng.uniform(0.1, 0.3)
        return FacilityType.TERM_LOAN, 0.0

    if segment == Segment.CORPORATE_REAL_ESTATE:
        roll = rng.random()
        if roll < 0.20:
            return FacilityType.COMMITTED_UNDRAWN, rng.uniform(0.2, 0.5)
        if roll < 0.30:
            return FacilityType.GUARANTEE, rng.uniform(0.1, 0.3)
        return FacilityType.TERM_LOAN, 0.0

    if segment == Segment.CORPORATE_OIL_GAS:
        if rng.random() < 0.30:
            return FacilityType.REVOLVING, rng.uniform(0.2, 0.4)
        return FacilityType.TERM_LOAN, 0.0

    return FacilityType.TERM_LOAN, 0.0


def _sample_deferrals(
    rng: random.Random,
    segment: Segment,
    dpd: int,
) -> int:
    """
    Sample deferral history (CBUAE SICR trigger).

    Retail products don't track deferrals at loan level.
    """
    if segment in (Segment.CREDIT_CARD, Segment.RETAIL_PERSONAL):
        return 0

    base_prob = 0.05
    if dpd >= 30:
        base_prob = 0.40
    elif dpd > 0:
        base_prob = 0.20

    if rng.random() > base_prob:
        return 0

    return rng.choice([1, 2, 2, 3, 3, 4])


def _spread_exposure(
    rng: random.Random,
    total: float,
    count: int,
) -> list[float]:
    """
    Divide `total` exposure into `count` loans with Pareto-like distribution.

    Adds ±3% random noise to the segment total so the portfolio doesn't
    look artificially exact.
    """
    jitter = rng.uniform(0.97, 1.03)
    effective_total = total * jitter

    weights = [rng.random() ** 2 for _ in range(count)]
    total_w = sum(weights)
    return [(w / total_w) * effective_total for w in weights]


# ---------------------------------------------------------------------------
# Main generator
# ---------------------------------------------------------------------------

def generate_portfolio(
    seed: int = 42,
    reporting_date: Optional[date] = None,
    portfolio_name: str = "UAE Mid-Tier Bank — Synthetic Book",
) -> Portfolio:
    """Generate a synthetic UAE portfolio."""
    rng = random.Random(seed)

    if reporting_date is None:
        reporting_date = date(2026, 10, 19)

    portfolio = Portfolio(
        name=portfolio_name,
        jurisdiction="AE",
        reporting_date=reporting_date,
    )

    loan_counter = 0

    for segment, target_exposure, count, is_islamic in SEGMENT_CONFIG:
        exposures = _spread_exposure(rng, target_exposure, count)

        for exposure in exposures:
            loan_counter += 1

            origination = reporting_date - timedelta(
                days=rng.randint(180, 365 * 10)
            )
            maturity = _sample_maturity(rng, segment, origination)

            dpd = _sample_dpd(rng, segment)
            deferral_count = _sample_deferrals(rng, segment, dpd)

            facility_type, undrawn_ratio = _sample_facility(rng, segment)
            undrawn = exposure * undrawn_ratio

            collateral_type, collateral_value = _sample_collateral(
                rng, segment, exposure
            )

            internal_rating = None
            if segment in (
                Segment.CORPORATE_REAL_ESTATE,
                Segment.CORPORATE_TRADING,
                Segment.CORPORATE_OIL_GAS,
                Segment.ISLAMIC_MURABAHA,
            ):
                internal_rating = _weighted_choice(rng, CORPORATE_RATING_WEIGHTS)

            years_in_business = None
            if segment == Segment.SME:
                years_in_business = _sample_years_in_business(rng)

            currency = "AED"
            if segment in (
                Segment.CORPORATE_TRADING,
                Segment.CORPORATE_OIL_GAS,
                Segment.ISLAMIC_MURABAHA,
            ) and rng.random() < 0.15:
                currency = "USD"

            loan = Loan(
                loan_id=f"L{loan_counter:05d}",
                segment=segment,
                currency=currency,
                outstanding_balance=round(exposure, 2),
                undrawn_amount=round(undrawn, 2),
                facility_type=facility_type,
                origination_date=origination,
                maturity_date=maturity,
                reporting_date=reporting_date,
                dpd=dpd,
                internal_rating=internal_rating,
                years_in_business=years_in_business,
                collateral_type=collateral_type,
                collateral_value=round(collateral_value, 2),
                deferral_count_24m=deferral_count,
                deferral_count_12m=min(deferral_count, 2) if deferral_count else 0,
                is_islamic=is_islamic,
            )
            portfolio.add(loan)

    return portfolio


# ---------------------------------------------------------------------------
# CSV output
# ---------------------------------------------------------------------------

def write_portfolio_csv(portfolio: Portfolio, path: Path) -> None:
    """Write portfolio to CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "loan_id", "segment", "currency",
            "outstanding_balance", "undrawn_amount", "facility_type",
            "origination_date", "maturity_date", "reporting_date",
            "dpd", "internal_rating", "years_in_business",
            "collateral_type", "collateral_value",
            "deferral_count_24m", "deferral_count_12m",
            "is_islamic",
        ])

        for loan in portfolio.loans:
            writer.writerow([
                loan.loan_id,
                loan.segment.value,
                loan.currency,
                f"{loan.outstanding_balance:.2f}",
                f"{loan.undrawn_amount:.2f}",
                loan.facility_type.value,
                loan.origination_date.isoformat() if loan.origination_date else "",
                loan.maturity_date.isoformat() if loan.maturity_date else "",
                loan.reporting_date.isoformat() if loan.reporting_date else "",
                loan.dpd,
                loan.internal_rating or "",
                f"{loan.years_in_business:.2f}" if loan.years_in_business else "",
                loan.collateral_type.value,
                f"{loan.collateral_value:.2f}",
                loan.deferral_count_24m,
                loan.deferral_count_12m,
                "Y" if loan.is_islamic else "N",
            ])


# ---------------------------------------------------------------------------
# Statistics summary
# ---------------------------------------------------------------------------

def print_portfolio_stats(portfolio: Portfolio) -> None:
    """Print distribution stats so you can verify realism."""
    from core.staging import classify_portfolio

    print("=" * 72)
    print(f"PORTFOLIO: {portfolio.name}")
    print("=" * 72)
    print(f"Loans:              {len(portfolio):,}")
    print(f"Total exposure:     AED {portfolio.total_exposure:,.0f}")
    print(f"Reporting date:     {portfolio.reporting_date}")

    # By segment
    print("\nBy segment:")
    print(f"  {'Segment':<25} {'Count':>6} {'Exposure (AED)':>18} {'% of book':>10}")
    print("  " + "-" * 62)
    by_seg = {}
    for loan in portfolio.loans:
        seg = loan.segment.value
        if seg not in by_seg:
            by_seg[seg] = {"count": 0, "exposure": 0.0}
        by_seg[seg]["count"] += 1
        by_seg[seg]["exposure"] += loan.outstanding_balance
    total_exp = portfolio.total_exposure
    for seg, stats in sorted(by_seg.items()):
        pct = stats["exposure"] / total_exp * 100
        print(f"  {seg:<25} {stats['count']:>6,} {stats['exposure']:>18,.0f} {pct:>9.1f}%")

    # By stage
    print("\nBy stage (post-classification):")
    staging = classify_portfolio(portfolio)
    stage_stats = {1: {"count": 0, "exposure": 0.0},
                   2: {"count": 0, "exposure": 0.0},
                   3: {"count": 0, "exposure": 0.0}}
    loan_map = {l.loan_id: l for l in portfolio.loans}
    for s in staging:
        loan = loan_map[s.loan_id]
        stage_stats[s.stage.value]["count"] += 1
        stage_stats[s.stage.value]["exposure"] += loan.outstanding_balance

    total_count = len(portfolio)
    print(f"  {'Stage':<10} {'Count':>6} {'% count':>9} {'Exposure':>18} {'% exposure':>10}")
    print("  " + "-" * 60)
    for stg in (1, 2, 3):
        st = stage_stats[stg]
        print(
            f"  {f'Stage {stg}':<10} {st['count']:>6,} "
            f"{st['count']/total_count*100:>8.1f}% "
            f"{st['exposure']:>18,.0f} "
            f"{st['exposure']/total_exp*100:>9.1f}%"
        )

    # DPD distribution
    print("\nDPD distribution:")
    dpd_buckets_count = {0: 0, "1-29": 0, "30-59": 0, "60-89": 0, "90+": 0}
    for loan in portfolio.loans:
        if loan.dpd == 0:
            dpd_buckets_count[0] += 1
        elif loan.dpd < 30:
            dpd_buckets_count["1-29"] += 1
        elif loan.dpd < 60:
            dpd_buckets_count["30-59"] += 1
        elif loan.dpd < 90:
            dpd_buckets_count["60-89"] += 1
        else:
            dpd_buckets_count["90+"] += 1
    for bucket, count in dpd_buckets_count.items():
        print(f"  {str(bucket):<10} {count:>6,}  ({count/total_count*100:>5.1f}%)")

    # Islamic exposure
    islamic_exp = sum(l.outstanding_balance for l in portfolio.loans if l.is_islamic)
    print(f"\nIslamic exposure:   AED {islamic_exp:,.0f} "
          f"({islamic_exp/total_exp*100:.1f}% of book)")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Generate synthetic UAE portfolio")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=str, default="data/sample_portfolio.csv")
    parser.add_argument("--reporting-date", type=str, default="2026-10-19")
    args = parser.parse_args()

    rd = date.fromisoformat(args.reporting_date)
    portfolio = generate_portfolio(seed=args.seed, reporting_date=rd)

    print_portfolio_stats(portfolio)

    out_path = Path(args.out)
    write_portfolio_csv(portfolio, out_path)
    print(f"\nWritten to: {out_path}")


if __name__ == "__main__":
    main()