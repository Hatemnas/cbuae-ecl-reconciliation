"""
Streamlit dashboard for the IFRS 9 ECL + CBUAE reconciliation tool.

Run with:
    streamlit run app.py
"""

import io
import streamlit as st
import pandas as pd
from datetime import date, datetime

from core.engine import run_ecl
from data.generator import generate_portfolio
from core.models import (
    Segment, Stage, Loan, Portfolio, CollateralType, FacilityType
)

# Reporting imports
from reporting.excel_report import generate_excel_report
from reporting.pdf_report import generate_pdf_report

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="IFRS 9 ECL & CBUAE Reconciliation",
    page_icon="🏦",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

REPORTING_DATE = date(2026, 10, 19)

# Stress-view overlay: reduce IFRS 9 Stage 1+2 by this percentage
# to simulate a regulatory overlay or model downgrade.
STRESS_IFRS9_REDUCTION = 0.20

# ---------------------------------------------------------------------------
# Cached data loading (Synthetic Demo)
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner="Generating synthetic portfolio...")
def load_synthetic_portfolio():
    """Load (or generate) the synthetic portfolio. Cached per session."""
    return generate_portfolio(seed=42, reporting_date=REPORTING_DATE)

@st.cache_data(show_spinner="Running ECL pipeline...")
def load_synthetic_ecl_results():
    """Run the full pipeline once on synthetic data, return the result dict."""
    portfolio = load_synthetic_portfolio()
    return portfolio, run_ecl(portfolio, jurisdiction="AE", verbose=False)

# ---------------------------------------------------------------------------
# CSV Upload Parser
# ---------------------------------------------------------------------------

def parse_uploaded_csv(uploaded_file):
    """Reads a client CSV and converts it into our Loan objects."""
    df = pd.read_csv(uploaded_file)
    loans = []
    
    for _, row in df.iterrows():
        # Handle dates safely (supports YYYY-MM-DD and DD/MM/YYYY)
        def parse_date(d):
            if pd.isna(d) or not d or str(d).strip() == "": 
                return None
            
            # Try the standard format first
            try:
                return datetime.strptime(str(d)[:10], "%Y-%m-%d").date()
            except ValueError:
                # If that fails, let Pandas figure out the format
                try:
                    return pd.to_datetime(d).date()
                except Exception:
                    return None
            
        loan = Loan(
            loan_id=str(row['loan_id']),
            segment=Segment(row['segment']),
            currency=str(row['currency']),
            outstanding_balance=float(row['outstanding_balance']),
            undrawn_amount=float(row['undrawn_amount']),
            facility_type=FacilityType(row['facility_type']),
            origination_date=parse_date(row.get('origination_date')),
            maturity_date=parse_date(row.get('maturity_date')),
            reporting_date=parse_date(row.get('reporting_date')),
            dpd=int(row['dpd']),
            internal_rating=row.get('internal_rating') if pd.notna(row.get('internal_rating')) else None,
            years_in_business=float(row['years_in_business']) if pd.notna(row.get('years_in_business')) else None,
            collateral_type=CollateralType(row['collateral_type']),
            collateral_value=float(row['collateral_value']),
            deferral_count_24m=int(row['deferral_count_24m']),
            deferral_count_12m=int(row['deferral_count_12m']),
            is_islamic=str(row['is_islamic']).upper() in ['Y', 'YES', 'TRUE', '1']
        )
        loans.append(loan)
        
    return Portfolio(
        name="Uploaded Client Portfolio",
        jurisdiction="AE",
        reporting_date=loans[0].reporting_date if loans else datetime.today().date(),
        loans=loans
    )

# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def fmt_money(amount: float, unit: str = "AED") -> str:
    return f"{unit} {amount:,.0f}"

def fmt_millions(amount: float, unit: str = "AED") -> str:
    return f"{unit} {amount/1e6:,.1f}M"

def fmt_pct(value: float, decimals: int = 1) -> str:
    return f"{value*100:.{decimals}f}%"

# ---------------------------------------------------------------------------
# Sidebar: Data Source
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("Data Source")
    
    # 1. Provide a template for the client
    try:
        with open("data/sample_portfolio.csv", "rb") as f:
            st.download_button(
                label="📥 Download CSV Template",
                data=f,
                file_name="ECL_Template.csv",
                mime="text/csv",
                help="Use this template to format your bank's loan book."
            )
    except FileNotFoundError:
        st.warning("Template file not found. Generate it first via `python -m data.generator`")

    # 2. Upload their real data
    uploaded_file = st.file_uploader("Upload your loan book (CSV)", type=["csv"])
    
    st.markdown("---")
    st.markdown("**Demo Mode**")
    st.caption("If no file is uploaded, the app will use a synthetic AED 12.7B UAE bank portfolio.")

# ---------------------------------------------------------------------------
# Load data (Uploaded or Cached Synthetic)
# ---------------------------------------------------------------------------

if uploaded_file is not None:
    try:
        with st.spinner("Processing client portfolio..."):
            portfolio = parse_uploaded_csv(uploaded_file)
            results = run_ecl(portfolio, jurisdiction="AE", verbose=False)
        st.sidebar.success(f"Loaded {len(portfolio)} loans from CSV.")
    except Exception as e:
        st.sidebar.error(f"Error parsing CSV: {e}")
        st.stop()
else:
    # Fallback to synthetic data
    portfolio, results = load_synthetic_ecl_results()

ecl = results["ecl"]
reconciliation = results["reconciliation"]

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.title("IFRS 9 ECL & CBUAE Reconciliation")
st.caption(
    f"{portfolio.name} · "
    f"Reporting date: {portfolio.reporting_date} · "
    f"Jurisdiction: AE · Rule: CBUAE {reconciliation.rule_version}"
)

# ---------------------------------------------------------------------------
# Scenario toggle
# ---------------------------------------------------------------------------

st.markdown("### View")
view_cols = st.columns([1, 1, 4])
with view_cols[0]:
    view_mode = st.radio(
        "Scenario",
        options=["Reported", "Stress"],
        horizontal=True,
        help=(
            "**Reported:** Uses current PD/LGD assumptions. "
            "**Stress:** Simulates a 20% reduction in IFRS 9 provisions "
            "(e.g. regulatory overlay) to demonstrate the impairment reserve trigger."
        ),
    )

# Effective IFRS 9 Stage 1+2 depends on view mode
ifrs9_s1s2 = reconciliation.ifrs9_stage_1_2_ecl
cbuae_gp = reconciliation.regulatory_provision

if view_mode == "Stress":
    ifrs9_s1s2_effective = ifrs9_s1s2 * (1 - STRESS_IFRS9_REDUCTION)
else:
    ifrs9_s1s2_effective = ifrs9_s1s2

reserve_required = max(0.0, cbuae_gp - ifrs9_s1s2_effective)

# ---------------------------------------------------------------------------
# KPI row
# ---------------------------------------------------------------------------

st.markdown("---")
kpi_cols = st.columns(4)

with kpi_cols[0]:
    st.metric(label="Total Loans", value=f"{len(portfolio):,}")

with kpi_cols[1]:
    st.metric(label="Total Exposure", value=fmt_millions(portfolio.total_exposure))

with kpi_cols[2]:
    stage3_exp = ecl.stage_3_exposure
    total_exp = ecl.stage_1_exposure + ecl.stage_2_exposure + ecl.stage_3_exposure
    stage3_pct = stage3_exp / total_exp if total_exp else 0
    st.metric(
        label="Stage 3 Exposure",
        value=f"{stage3_pct*100:.1f}%",
        delta=f"{fmt_millions(stage3_exp)}",
        delta_color="inverse",
    )

with kpi_cols[3]:
    st.metric(
        label="IFRS 9 Stage 1+2",
        value=fmt_millions(ifrs9_s1s2_effective),
        delta=f"vs CBUAE {fmt_millions(cbuae_gp)}",
        delta_color="off",
    )

# ---------------------------------------------------------------------------
# Main content: two columns
# ---------------------------------------------------------------------------

st.markdown("---")
col_left, col_right = st.columns([1, 1])

# ---------------------------------------------------------------------------
# Left column: portfolio breakdown
# ---------------------------------------------------------------------------

with col_left:
    st.markdown("#### IFRS 9 ECL by Stage")

    stage_df = pd.DataFrame({
        "Stage": ["Stage 1 (12m)", "Stage 2 (lifetime)", "Stage 3 (credit-impaired)"],
        "Exposure (AED M)": [
            ecl.stage_1_exposure / 1e6,
            ecl.stage_2_exposure / 1e6,
            ecl.stage_3_exposure / 1e6,
        ],
        "ECL (AED M)": [
            ecl.stage_1_ecl / 1e6,
            ecl.stage_2_ecl / 1e6,
            ecl.stage_3_ecl / 1e6,
        ],
        "Coverage %": [
            (ecl.stage_1_ecl / ecl.stage_1_exposure * 100) if ecl.stage_1_exposure else 0,
            (ecl.stage_2_ecl / ecl.stage_2_exposure * 100) if ecl.stage_2_exposure else 0,
            (ecl.stage_3_ecl / ecl.stage_3_exposure * 100) if ecl.stage_3_exposure else 0,
        ],
    })

    st.dataframe(
        stage_df.style.format({
            "Exposure (AED M)": "{:,.0f}",
            "ECL (AED M)": "{:,.0f}",
            "Coverage %": "{:.2f}%",
        }),
        hide_index=True,
        use_container_width=True,
    )

    total_ecl = ecl.total_ecl()
    total_exposure = total_exp
    total_coverage = total_ecl / total_exposure * 100 if total_exposure else 0

    st.markdown(
        f"**Total ECL:** {fmt_millions(total_ecl)}  ·  "
        f"**Total coverage:** {total_coverage:.2f}%"
    )

    st.markdown("#### Exposure by Segment")

    seg_data = {}
    for loan in portfolio.loans:
        seg = loan.segment.value
        seg_data[seg] = seg_data.get(seg, 0) + loan.outstanding_balance

    seg_df = pd.DataFrame({
        "Segment": list(seg_data.keys()),
        "Exposure (AED M)": [v / 1e6 for v in seg_data.values()],
    }).sort_values("Exposure (AED M)", ascending=False)

    st.bar_chart(seg_df.set_index("Segment"), use_container_width=True)

# ---------------------------------------------------------------------------
# Right column: CBUAE reconciliation (the money shot)
# ---------------------------------------------------------------------------

with col_right:
    st.markdown("#### CBUAE Circular 3/2024 — Reconciliation")

    recon_df = pd.DataFrame({
        "Item": [
            "Credit RWA (Basel III Standardized)",
            "CBUAE General Provision (1.50% × RWA)",
            "IFRS 9 Stage 1+2 Provisions",
        ],
        "AED": [
            reconciliation.credit_rwa,
            cbuae_gp,
            ifrs9_s1s2_effective,
        ],
    })

    st.dataframe(
        recon_df.style.format({"AED": "{:,.0f}"}),
        hide_index=True,
        use_container_width=True,
    )

    st.markdown("---")

    if reserve_required > 0:
        st.error(
            f"### ⚠️ Impairment Reserve Required\n"
            f"**{fmt_money(reserve_required)}**\n\n"
            f"IFRS 9 provisions are below the CBUAE floor. "
            f"The difference must be appropriated from retained earnings "
            f"to a non-distributable reserve."
        )
    else:
        st.success(
            f"### ✅ No Impairment Reserve Required\n"
            f"IFRS 9 provisions ({fmt_millions(ifrs9_s1s2_effective)}) "
            f"exceed the CBUAE floor ({fmt_millions(cbuae_gp)}).\n\n"
            f"Headroom: **{fmt_money(ifrs9_s1s2_effective - cbuae_gp)}**"
        )

    if reserve_required > 0:
        st.markdown("##### Journal Entry")
        je_df = pd.DataFrame({
            "Account": [
                "Dr. Retained Earnings",
                "  Cr. Non-Distributable Impairment Reserve",
            ],
            "Amount (AED)": [reserve_required, reserve_required],
        })
        st.dataframe(
            je_df.style.format({"Amount (AED)": "{:,.0f}"}),
            hide_index=True,
            use_container_width=True,
        )

# ---------------------------------------------------------------------------
# Full reconciliation detail (expandable)
# ---------------------------------------------------------------------------

st.markdown("---")

with st.expander("📋 Full reconciliation detail (audit trail)", expanded=False):
    st.markdown("#### Inputs and calculation trace")

    detail_df = pd.DataFrame({
        "Item": [
            "Credit RWA",
            "Reserve floor percentage",
            "CBUAE General Provision",
            "IFRS 9 Stage 1+2 (as reported)",
            "Adjustment (stress view)",
            "IFRS 9 Stage 1+2 (effective)",
            "Impairment reserve required",
        ],
        "Value": [
            fmt_money(reconciliation.credit_rwa),
            f"{reconciliation.reserve_floor_percentage*100:.2f}%",
            fmt_money(cbuae_gp),
            fmt_money(reconciliation.ifrs9_stage_1_2_ecl),
            f"-{fmt_money(reconciliation.ifrs9_stage_1_2_ecl - ifrs9_s1s2_effective)}" if view_mode == "Stress" else "—",
            fmt_money(ifrs9_s1s2_effective),
            fmt_money(reserve_required),
        ],
    })

    st.dataframe(detail_df, hide_index=True, use_container_width=True)

    st.markdown("#### Rule citations")
    for note in reconciliation.notes:
        st.markdown(f"- {note}")

# ---------------------------------------------------------------------------
# Segment-level ECL breakdown
# ---------------------------------------------------------------------------

st.markdown("---")
st.markdown("#### ECL by Segment")

loan_map = {l.loan_id: l for l in portfolio.loans}
seg_ecl = {}
seg_exposure = {}

for loan_result in ecl.loan_results:
    loan = loan_map.get(loan_result.loan_id)
    if not loan:
        continue
    seg = loan.segment.value
    seg_ecl[seg] = seg_ecl.get(seg, 0) + loan_result.ecl_final
    seg_exposure[seg] = seg_exposure.get(seg, 0) + loan_result.ead

seg_rows = []
for seg in sorted(seg_ecl.keys()):
    exp = seg_exposure[seg]
    e = seg_ecl[seg]
    seg_rows.append({
        "Segment": seg,
        "Exposure (AED M)": exp / 1e6,
        "ECL (AED M)": e / 1e6,
        "Coverage %": (e / exp * 100) if exp else 0,
    })

seg_table = pd.DataFrame(seg_rows).sort_values("Exposure (AED M)", ascending=False)

st.dataframe(
    seg_table.style.format({
        "Exposure (AED M)": "{:,.0f}",
        "ECL (AED M)": "{:,.1f}",
        "Coverage %": "{:.2f}%",
    }),
    hide_index=True,
    use_container_width=True,
)

# ---------------------------------------------------------------------------
# Download section
# ---------------------------------------------------------------------------

st.markdown("---")
st.markdown("#### Generate Reports (English / Arabic)")

dl_cols = st.columns([1, 1, 2])

with dl_cols[0]:
    if st.button("📊 Generate Excel"):
        excel_buffer = io.BytesIO()
        generate_excel_report(portfolio, ecl, reconciliation, excel_buffer)
        
        st.download_button(
            label="📥 Download Excel (.xlsx)",
            data=excel_buffer.getvalue(),
            file_name=f"CBUAE_Reconciliation_{portfolio.reporting_date}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

with dl_cols[1]:
    if st.button("📄 Generate PDF"):
        pdf_buffer = io.BytesIO()
        generate_pdf_report(portfolio, ecl, reconciliation, pdf_buffer)
        
        st.download_button(
            label="📥 Download PDF (.pdf)",
            data=pdf_buffer.getvalue(),
            file_name=f"CBUAE_Reconciliation_{portfolio.reporting_date}.pdf",
            mime="application/pdf",
        )

# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------

st.markdown("---")
st.caption(
    "Model version 0.1 · "
    f"Rule: CBUAE {reconciliation.rule_version} · "
    f"Data source: {portfolio.name} · "
    "For demo purposes only"
)