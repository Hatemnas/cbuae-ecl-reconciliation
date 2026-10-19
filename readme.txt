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

A modular, extensible regulatory reporting platform designed for UAE banks to automate Expected Credit Loss (ECL) calculations and the CBUAE Circular 3/2024 Impairment Reserve reconciliation.

## 📖 1. The Business Problem
Under UAE regulations, banks must calculate provisions twice:
1.  **Accounting (IFRS 9):** Expected Credit Losses (Stage 1, 2, and 3).
2.  **Regulatory (CBUAE Circular 3/2024):** A floor of 1.50% of Credit Risk-Weighted Assets (RWA).

Here is the complete, comprehensive `README.md` file for your project. It contains every detail needed to understand the architecture, run the app, modify the parameters, and explain the business logic to a CFO or auditor.

Create a file named **`README.md`** in the root of your `ecl-platform` folder and paste this in.

***

```markdown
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
```

---

## 🚀 3. Quick Start Guide

### Prerequisites
- Python 3.11 or newer
- A modern web browser

### Installation
1. Clone the repository:
   ```bash
   git clone https://github.com/YOUR_USERNAME/cbuae-ecl-reconciliation.git
   cd cbuae-ecl-reconciliation
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # Mac/Linux:
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### Running the App
```bash
streamlit run app.py
```
The dashboard will open at `http://localhost:8501`.

### Running via Terminal (No UI)
To generate the portfolio, run the ECL, and print the CBUAE reconciliation to your terminal:
```bash
python run_demo.py
```

---

## ⚙️ 4. How to Modify Parameters

The system is designed so you rarely need to touch the core math. Here is where to change things based on your needs.

### A. Changing Regulatory Rules (UAE)
**File:** `plugins/cbuae/rules.yaml`
- **Reserve Floor:** Change `reserve_floor: percentage: 0.0150` (to 0.0200 for 2.0%).
- **Risk Weights:** Adjust the Basel III weights for Corporate, Retail, and SME under `risk_weights:`.
- **Staging Rules:** Change the `sicr_dpd_threshold` (e.g., from 30 to 45 days).

### B. Changing Credit Risk Curves (PD / LGD)
**File:** `core/pd_lgd_curves.py`
- **Corporate PD:** Look for `CORPORATE_PD_1Y` and `CORPORATE_PD_CUMULATIVE`. Modify the decimals (e.g., change BBB from 0.0060 to 0.0080).
- **Retail PD:** Look for `RETAIL_PD_BY_DPD`. Modify the buckets.
- **LGD:** Look for `SECURED_LGD` and `UNSECURED_LGD`. Adjust the percentages based on your bank's historical recovery data.
- **CCF:** Look for `CCF_TABLE` to adjust Credit Conversion Factors for undrawn amounts.

### C. Changing Macroeconomic Scenarios
**File:** `core/scenarios.py`
- **Variables & Forecasts:** Look for `UAE_MACRO_FORECASTS`. Update the Base, Upside, and Downside values for Brent Oil, GDP, CPI, etc.
- **Scenario Weights:** Look for `DEFAULT_SCENARIO_WEIGHTS`. Change the probabilities (e.g., from 10/30/60 to 20/50/30).
- **PD Elasticities:** Look for `PD_ELASTICITIES`. Change how sensitive a specific segment is to a macro variable (e.g., how much SME PD rises if GDP drops by 1%).

### D. Changing the Synthetic Portfolio
**File:** `data/generator.py`
- **Segment Sizes:** Look for `SEGMENT_CONFIG`. Change the target exposure (e.g., increase Islamic Murabaha from 2.5B to 3.0B).
- **Delinquency Rates:** Look for `DPD_BUCKETS`. Change the baseline percentages for Stage 1/2/3.
- **Segment Stress:** Look for `SEGMENT_DPD_MULTIPLIERS`. Make real estate more stressed (e.g., 1.4 to 1.8) or mortgages safer (e.g., 0.7 to 0.5).

### E. Adding a New Country (e.g., Saudi Arabia - SAMA)
Because of the plugin architecture, you don't need to rewrite the engine.
1. Create a folder: `plugins/sama/`
2. Add a `rules.yaml` with SAMA's risk weights and reserve floor.
3. Add a `plugin.py` that inherits from `plugins/base.py`.
4. Register it in `core/engine.py` inside the `_load_plugin()` function.
5. Add a SAMA button to `app.py` if you want the user to switch jurisdictions.

---

## 📊 5. The Dashboard (How it Works)

When you open `app.py` in the browser, you interact with three main components:

1.  **The Scenario Toggle (Reported vs. Stress):**
    - **Reported:** Uses the current PD/LGD curves. (In our synthetic book, this results in AED 0 reserve because IFRS 9 > CBUAE).
    - **Stress:** Artificially reduces IFRS 9 Stage 1+2 by 20% (simulating a regulatory overlay or model downgrade). This demonstrates what happens when the CBUAE floor is breached.
2.  **The KPI Tiles:** Total Loans, Total Exposure, Stage 3 Ratio, and IFRS 9 Stage 1+2.
3.  **The Reconciliation Panel:** The core of the product. It shows Credit RWA, CBUAE GP, IFRS 9, and the resulting Impairment Reserve (with the Journal Entry if triggered).

---

## 📄 6. Reporting Module (Excel & PDF)

The app generates two bilingual outputs:

- **Excel (`.xlsx`):** Contains 6 tabs. The "Loan-Level" tab is crucial for auditors who need to sample individual loans.
- **PDF (`.pdf`):** A 3-page executive summary. 
  - *Note on Arabic Support:* The PDF generator automatically downloads the Amiri Arabic font from Google Fonts on the first run to ensure proper Right-to-Left (RTL) rendering. If you run this on a server without internet access, you must place `Amiri-Regular.ttf` inside the `reporting/` folder.

---

## 🛡️ 7. Audit & Model Validation

If a CFO or Auditor asks, "How do we know this math is right?"
Hand them the **`docs/model_validation.md`** file. It contains:
- The exact formula for ECL.
- The source of every PD/LGD number (Basel III / GCC Bank benchmarks).
- The CBUAE Circular citations (Article 6 for the reserve, Article 7 for staging).
- A list of known limitations (e.g., we use segment average EIR instead of loan-level EIR).

---

## 🌍 8. Deployment (Streamlit Cloud)

To share this with a client:
1. Push the code to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io/).
3. Link your GitHub account.
4. Select the repository and set the Main file path to `app.py`.
5. Click Deploy. (Ensure `venv/` is in your `.gitignore` so it doesn't upload 10,000 local files).

Historically, this reconciliation takes weeks in Excel. This tool automates the entire pipeline in seconds, provides a full audit trail, and generates bilingual (English/Arabic) reports.

```