# IFRS 9 ECL & CBUAE Reconciliation Platform

A modular, extensible regulatory reporting platform designed for UAE banks to automate Expected Credit Loss (ECL) calculations and the CBUAE Circular 3/2024 Impairment Reserve reconciliation.

## 📖 1. The Business Problem
Under UAE regulations, banks must calculate provisions twice:
1.  **Accounting (IFRS 9):** Expected Credit Losses (Stage 1, 2, and 3).
2.  **Regulatory (CBUAE Circular 3/2024):** A floor of 1.50% of Credit Risk-Weighted Assets (RWA).

If the IFRS 9 Stage 1+2 provisions are **lower** than the CBUAE floor, the difference must be transferred from Retained Earnings to a **Non-Distributable Impairment Reserve**. 

Historically, this reconciliation takes weeks in Excel. This tool automates the entire pipeline in seconds, provides a full audit trail, and generates bilingual (English/Arabic) reports.

---

## 🏗️ 2. Architecture & Project Structure

The platform is built to scale across the GCC. The core IFRS 9 math is separated from the local regulatory rules.

```text
ecl-platform/
├── app.py                     # The Streamlit dashboard (UI)
├── requirements.txt           # Python dependencies
├── run_demo.py                # Terminal script to run the full pipeline
├── README.md                  # This file
│
├── core/                      # Universal IFRS 9 Engine (No UAE-specific code here)
│   ├── models.py              # Data classes (Loan, Portfolio, ECLResult)
│   ├── pd_lgd_curves.py       # PD, LGD, and CCF lookup tables
│   ├── staging.py             # IFRS 9 Stage 1/2/3 classification
│   ├── scenarios.py           # Macro-economic scenario engine (UAE specific vars)
│   ├── ecl_calculator.py      # The ECL math (PD x LGD x EAD x Discount)
│   └── engine.py              # Orchestrator (wires core + plugins together)
│
├── plugins/                   # Regulatory Plugins (Modular by Country)
│   ├── base.py                # Abstract interface for all regulators
│   └── cbuae/                 # UAE Central Bank Plugin
│       ├── plugin.py          # RWA calculation & Reserve logic
│       └── rules.yaml         # CBUAE Circular 3/2024 parameters
│
├── data/                      # Synthetic Data Generation
│   └── generator.py           # Generates a realistic AED 12.7B UAE bank portfolio
│
├── reporting/                 # Bilingual Reports
│   ├── excel_report.py        # OpenPyXL 7-sheet Excel generator
│   ├── pdf_report.py          # ReportLab PDF generator (with Arabic font support)
│   └── i18n/                  # Translation files (en.json, ar.json)
│
└── docs/
    └── model_validation.md    # Audit document for risk committees
