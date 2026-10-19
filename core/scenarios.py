"""
Macro scenario engine for IFRS 9 forward-looking PD.

PD multipliers are derived from:
  1. Macro variable forecasts (Brent, GDP, CPI, Dubai property, unemployment)
  2. PD elasticities (RELATIVE sensitivity by segment)

The elasticities are RELATIVE — expressed as the fraction of base PD
that changes per unit move in the macro variable. This makes the
multiplier consistent across segments with very different base PDs
(e.g. mortgages at 0.5% vs credit cards at 4%).

LGD multipliers apply ONLY to collateralized exposures — unsecured
exposures don't benefit from collateral price recovery in an upside
scenario, so their LGD stays flat.
"""

from dataclasses import dataclass, field

from core.models import Scenario, Segment


# ---------------------------------------------------------------------------
# Macro variable definitions (UAE-specific)
# ---------------------------------------------------------------------------

@dataclass
class MacroForecast:
    """One macro variable forecast across scenarios."""
    name: str
    unit: str
    base: float
    upside: float
    downside: float


# Default UAE forecasts — CBUAE, IMF, bank disclosures, Dec 2025 vintage
UAE_MACRO_FORECASTS = {
    "brent_oil":          MacroForecast("Brent Oil",              "USD/bbl", 73.5, 77.9, 58.6),
    "real_gdp_growth":    MacroForecast("Real GDP Growth",        "%",        3.1,  4.9, -2.2),
    "non_oil_gdp_growth": MacroForecast("Non-Oil GDP Growth",     "%",        4.2,  5.0,  2.8),
    "cpi_inflation":      MacroForecast("CPI Inflation",          "%",        1.7,  1.8,  1.1),
    "dubai_property":     MacroForecast("Dubai Real Estate Index","% chg",    7.0, 15.2,  0.0),
    "unemployment":       MacroForecast("Unemployment Rate",      "%",        2.7,  2.4,  4.5),
}


# ---------------------------------------------------------------------------
# PD elasticities — RELATIVE (fraction of base PD per unit macro shift)
# ---------------------------------------------------------------------------
# Interpretation:
#   elasticity = -0.06 means a 1 pp rise in GDP → 6% lower PD
#   elasticity = +0.08 means a 1 pp rise in unemployment → 8% higher PD
#   elasticity = -0.08 means a 10 USD rise in Brent → 8% lower PD
#                  (oil is normalized: 10 USD = 1 unit)

PD_ELASTICITIES = {
    # Oil
    ("brent_oil", "all_corporate"):          -0.03,
    ("brent_oil", "corporate_oil_gas"):      -0.08,
    ("brent_oil", "sme"):                    -0.04,

    # GDP growth
    ("real_gdp_growth", "all_corporate"):    -0.06,
    ("real_gdp_growth", "sme"):              -0.10,
    ("real_gdp_growth", "retail"):           -0.05,

    # Unemployment
    ("unemployment", "retail"):               0.08,
    ("unemployment", "retail_mortgage"):      0.06,
    ("unemployment", "sme"):                  0.10,

    # Dubai property — halved from previous calibration
    ("dubai_property", "corporate_real_estate"): -0.025,
    ("dubai_property", "retail_mortgage"):       -0.030,

    # Inflation
    ("cpi_inflation", "retail"):              0.04,
}


# ---------------------------------------------------------------------------
# Default scenario weights
# ---------------------------------------------------------------------------

DEFAULT_SCENARIO_WEIGHTS = {
    Scenario.UPSIDE:   0.10,
    Scenario.BASE:     0.30,
    Scenario.DOWNSIDE: 0.60,
}


# ---------------------------------------------------------------------------
# LGD multipliers — applied ONLY to collateralized exposures
# ---------------------------------------------------------------------------

LGD_SCENARIO_MULTIPLIERS = {
    Scenario.UPSIDE:   0.95,
    Scenario.BASE:     1.00,
    Scenario.DOWNSIDE: 1.10,
}


# ---------------------------------------------------------------------------
# Scenario engine
# ---------------------------------------------------------------------------

@dataclass
class ScenarioEngine:
    """
    Computes scenario-weighted PD and LGD multipliers from macro forecasts.

    Usage:
        engine = ScenarioEngine()
        pd_mult = engine.weighted_pd_multiplier(Segment.CORPORATE_TRADING)
        lgd_mult = engine.weighted_lgd_multiplier()
    """
    forecasts: dict = field(default_factory=lambda: dict(UAE_MACRO_FORECASTS))
    weights: dict = field(default_factory=lambda: dict(DEFAULT_SCENARIO_WEIGHTS))
    elasticities: dict = field(default_factory=lambda: dict(PD_ELASTICITIES))

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate_weights(self) -> None:
        total = sum(self.weights.values())
        if abs(total - 1.0) > 0.001:
            raise ValueError(
                f"Scenario weights must sum to 1.0 (got {total:.4f})"
            )

    # ------------------------------------------------------------------
    # Segment mapping
    # ------------------------------------------------------------------

    def _segment_keys(self, segment: Segment) -> list[str]:
        if segment == Segment.CORPORATE_OIL_GAS:
            return ["all_corporate", "corporate_oil_gas"]
        if segment == Segment.CORPORATE_REAL_ESTATE:
            return ["all_corporate", "corporate_real_estate"]
        if segment == Segment.SME:
            return ["all_corporate", "sme"]
        if segment == Segment.RETAIL_MORTGAGE:
            return ["retail", "retail_mortgage"]
        if segment in (Segment.RETAIL_PERSONAL, Segment.CREDIT_CARD):
            return ["retail"]
        return ["all_corporate"]

    # ------------------------------------------------------------------
    # Macro → proportional PD shift
    # ------------------------------------------------------------------

    def _shift_for_variable(
        self,
        var: str,
        scenario: Scenario,
        segment: Segment,
    ) -> float:
        """Proportional PD shift (fraction of base PD) from one variable."""
        forecast = self.forecasts[var]
        shift_raw = getattr(forecast, scenario.value) - forecast.base

        # Oil is in USD/bbl — normalize 10 USD = 1 unit
        if var == "brent_oil":
            shift_raw = shift_raw / 10.0

        elasticity = 0.0
        for key in reversed(self._segment_keys(segment)):
            if (var, key) in self.elasticities:
                elasticity = self.elasticities[(var, key)]
                break

        return shift_raw * elasticity

    # ------------------------------------------------------------------
    # PD multiplier (multiplicative on base PD)
    # ------------------------------------------------------------------

    def pd_multiplier(self, segment: Segment, scenario: Scenario) -> float:
        """Multiplicative factor applied to base PD under a given scenario."""
        total_shift = 0.0
        for var in self.forecasts:
            total_shift += self._shift_for_variable(var, scenario, segment)
        # Clamp to realistic bounds: PD can drop 50% or rise 150% at most
        return max(0.5, min(2.5, 1.0 + total_shift))

    def weighted_pd_multiplier(self, segment: Segment) -> float:
        """Scenario-weighted PD multiplier for a segment."""
        self.validate_weights()
        return sum(
            weight * self.pd_multiplier(segment, scenario)
            for scenario, weight in self.weights.items()
        )

    # ------------------------------------------------------------------
    # LGD multiplier
    # ------------------------------------------------------------------

    def lgd_multiplier(self, scenario: Scenario) -> float:
        return LGD_SCENARIO_MULTIPLIERS[scenario]

    def weighted_lgd_multiplier(self) -> float:
        self.validate_weights()
        return sum(
            weight * LGD_SCENARIO_MULTIPLIERS[scenario]
            for scenario, weight in self.weights.items()
        )

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------

    def summary(self) -> list[dict]:
        rows = []
        for segment in Segment:
            rows.append({
                "segment": segment.value,
                "upside":   self.pd_multiplier(segment, Scenario.UPSIDE),
                "base":     self.pd_multiplier(segment, Scenario.BASE),
                "downside": self.pd_multiplier(segment, Scenario.DOWNSIDE),
                "weighted": self.weighted_pd_multiplier(segment),
            })
        return rows


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    engine = ScenarioEngine()

    print("=" * 72)
    print("SCENARIO ENGINE TEST (relative elasticities)")
    print("=" * 72)
    print(
        f"Weights: upside={engine.weights[Scenario.UPSIDE]:.0%}, "
        f"base={engine.weights[Scenario.BASE]:.0%}, "
        f"downside={engine.weights[Scenario.DOWNSIDE]:.0%}"
    )

    print("\nPer-segment PD multiplier (upside / base / downside / weighted):")
    print("-" * 72)
    for row in engine.summary():
        print(
            f"{row['segment']:<25} "
            f"{row['upside']:>5.2f} / "
            f"{row['base']:>5.2f} / "
            f"{row['downside']:>5.2f}  ->  "
            f"{row['weighted']:>5.2f}"
        )

    print(f"\nWeighted LGD multiplier: {engine.weighted_lgd_multiplier():.3f}")

    print("\n" + "=" * 72)
    print("EFFECTIVE PD EXAMPLES AFTER FIX")
    print("=" * 72)
    examples = [
        ("Corporate BBB (0.60% base)", 0.0060, Segment.CORPORATE_TRADING),
        ("Corporate BB  (1.80% base)", 0.0180, Segment.CORPORATE_TRADING),
        ("Oil & Gas BB  (1.80% base)", 0.0180, Segment.CORPORATE_OIL_GAS),
        ("SME            (4.00% base)", 0.0400, Segment.SME),
        ("Mortgage        (0.50% base)", 0.0050, Segment.RETAIL_MORTGAGE),
        ("Personal Loan   (2.50% base)", 0.0250, Segment.RETAIL_PERSONAL),
        ("Credit Card     (4.00% base)", 0.0400, Segment.CREDIT_CARD),
    ]
    for label, base_pd, seg in examples:
        mult = engine.weighted_pd_multiplier(seg)
        print(f"{label:<32} -> {base_pd*mult*100:>6.2f}%")

    print("\n" + "=" * 72)
    print("VALIDATION")
    print("=" * 72)
    try:
        bad = ScenarioEngine(weights={
            Scenario.UPSIDE: 0.5,
            Scenario.BASE: 0.3,
            Scenario.DOWNSIDE: 0.5,
        })
        bad.validate_weights()
        print("FAIL — invalid weights accepted")
    except ValueError as e:
        print(f"PASS — invalid weights rejected: {e}")