"""
Abstract RegulatoryPlugin interface.

Every jurisdiction implements this interface. Adding Saudi Arabia (SAMA),
Qatar (QCB), Bahrain (CBB), or Oman (CBO) later means creating a new
plugins/<jurisdiction>/plugin.py that subclasses this — no core changes.
"""

from abc import ABC, abstractmethod
from datetime import date
from pathlib import Path
from typing import Optional

from core.models import ECLResult, ReconciliationResult


class RegulatoryPlugin(ABC):
    """Interface every jurisdiction plugin must implement."""

    # ------------------------------------------------------------------
    # Metadata
    # ------------------------------------------------------------------

    @property
    @abstractmethod
    def jurisdiction_code(self) -> str:
        """ISO country code, e.g. 'AE', 'SA'."""
        ...

    @property
    @abstractmethod
    def regulator_name(self) -> str:
        """Regulator name, e.g. 'CBUAE', 'SAMA'."""
        ...

    @property
    @abstractmethod
    def rule_version(self) -> str:
        """Rule version identifier, e.g. 'Circular 3/2024'."""
        ...

    # ------------------------------------------------------------------
    # Required functionality
    # ------------------------------------------------------------------

    @abstractmethod
    def calculate_credit_rwa(self, loans: list) -> tuple[float, list[dict]]:
        """
        Compute Credit RWA under the jurisdiction's rules.

        Returns:
            (total_rwa, per_loan_breakdown)
        """
        ...

    @abstractmethod
    def calculate_regulatory_provision(
        self,
        credit_rwa: float,
        ecl_result: ECLResult,
    ) -> float:
        """Compute the regulator's minimum provision amount."""
        ...

    @abstractmethod
    def reconcile(
        self,
        ecl_result: ECLResult,
        loans: list,
        reporting_date: date,
    ) -> ReconciliationResult:
        """Full reconciliation: IFRS 9 vs regulatory provision."""
        ...


# ---------------------------------------------------------------------------
# Utility: load rules.yaml
# ---------------------------------------------------------------------------

def load_rules_yaml(jurisdiction: str) -> dict:
    """Load rules.yaml for a given jurisdiction."""
    import yaml
    rules_path = Path(__file__).parent / jurisdiction / "rules.yaml"
    if not rules_path.exists():
        raise FileNotFoundError(f"No rules.yaml for jurisdiction '{jurisdiction}'")
    with rules_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)