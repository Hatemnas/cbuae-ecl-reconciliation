import json
from pathlib import Path
from datetime import date
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils.dataframe import dataframe_to_rows

from core.models import ECLResult, ReconciliationResult, Portfolio

def _load_i18n(lang: str) -> dict:
    path = Path(__file__).parent / "i18n" / f"{lang}.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def _write_bilingual_header(ws, row, en_text, ar_text, is_title=False):
    font = Font(bold=True, size=14 if is_title else 11)
    fill = PatternFill(start_color="1F4E78" if is_title else "D9E1F2", fill_type="solid")
    color = "FFFFFF" if is_title else "000000"
    
    ws.cell(row=row, column=1, value=en_text).font = Font(bold=True, size=14 if is_title else 11, color=color)
    ws.cell(row=row, column=1).fill = fill
    ws.cell(row=row, column=2, value=ar_text).font = Font(bold=True, size=14 if is_title else 11, color=color)
    ws.cell(row=row, column=2).fill = fill
    ws.cell(row=row, column=2).alignment = Alignment(horizontal="right")

def generate_excel_report(portfolio: Portfolio, ecl: ECLResult, rec: ReconciliationResult, output_path: Path):
    en = _load_i18n("en")
    ar = _load_i18n("ar")
    
    wb = Workbook()
    
    # --- Sheet 1: Cover ---
    ws = wb.active
    ws.title = "Cover"
    ws.column_dimensions['A'].width = 40
    ws.column_dimensions['B'].width = 40
    
    _write_bilingual_header(ws, 1, en["title"], ar["title"], is_title=True)
    _write_bilingual_header(ws, 2, en["subtitle"], ar["subtitle"])
    
    ws.cell(row=4, column=1, value=en["reporting_date"]).font = Font(bold=True)
    ws.cell(row=4, column=2, value=portfolio.reporting_date.isoformat()).alignment = Alignment(horizontal="right")
    
    ws.cell(row=5, column=1, value=en["jurisdiction"]).font = Font(bold=True)
    ws.cell(row=5, column=2, value=rec.jurisdiction).alignment = Alignment(horizontal="right")
    
    ws.cell(row=6, column=1, value=en["rule_version"]).font = Font(bold=True)
    ws.cell(row=6, column=2, value=rec.rule_version).alignment = Alignment(horizontal="right")

    # --- Sheet 2: Portfolio Summary ---
    ws = wb.create_sheet("Portfolio Summary")
    _write_bilingual_header(ws, 1, en["executive_summary"], ar["executive_summary"], is_title=True)
    
    data = [
        (en["total_loans"], ar["total_loans"], len(portfolio)),
        (en["total_exposure"], ar["total_exposure"], portfolio.total_exposure),
        (en["ifrs9_s1s2"], ar["ifrs9_s1s2"], ecl.stage_1_2_ecl()),
        (en["cbuae_gp"], ar["cbuae_gp"], rec.regulatory_provision),
        (en["reserve_required"], ar["reserve_required"], rec.reserve_required),
    ]
    
    for i, (en_lbl, ar_lbl, val) in enumerate(data, start=3):
        ws.cell(row=i, column=1, value=en_lbl)
        ws.cell(row=i, column=2, value=ar_lbl).alignment = Alignment(horizontal="right")
        ws.cell(row=i, column=3, value=val).number_format = '#,##0'

    # --- Sheet 3: IFRS 9 Detail ---
    ws = wb.create_sheet("IFRS 9 Detail")
    _write_bilingual_header(ws, 1, en["executive_summary"], ar["executive_summary"], is_title=True)
    
    headers = [en["stage"], en["exposure"], en["ecl"], en["coverage"]]
    for col, h in enumerate(headers, start=1):
        ws.cell(row=3, column=col, value=h).font = Font(bold=True)
        
    stages = [
        (en["stage_1"], ecl.stage_1_exposure, ecl.stage_1_ecl),
        (en["stage_2"], ecl.stage_2_exposure, ecl.stage_2_ecl),
        (en["stage_3"], ecl.stage_3_exposure, ecl.stage_3_ecl),
    ]
    
    for r, (name, exp, ecl_amt) in enumerate(stages, start=4):
        cov = (ecl_amt / exp * 100) if exp else 0
        ws.cell(row=r, column=1, value=name)
        ws.cell(row=r, column=2, value=exp).number_format = '#,##0'
        ws.cell(row=r, column=3, value=ecl_amt).number_format = '#,##0'
        ws.cell(row=r, column=4, value=cov).number_format = '0.00"%"'

    # --- Sheet 4: CBUAE Reconciliation ---
    ws = wb.create_sheet("CBUAE Reconciliation")
    _write_bilingual_header(ws, 1, en["cbuae_recon"], ar["cbuae_recon"], is_title=True)
    
    ws.cell(row=3, column=1, value=en["credit_rwa"]).font = Font(bold=True)
    ws.cell(row=3, column=3, value=rec.credit_rwa).number_format = '#,##0'
    
    ws.cell(row=4, column=1, value=en["cbuae_gp"]).font = Font(bold=True)
    ws.cell(row=4, column=3, value=rec.regulatory_provision).number_format = '#,##0'
    
    ws.cell(row=5, column=1, value=en["ifrs9_s1s2"]).font = Font(bold=True)
    ws.cell(row=5, column=3, value=rec.ifrs9_stage_1_2_ecl).number_format = '#,##0'
    
    ws.cell(row=7, column=1, value=en["reserve_required"]).font = Font(bold=True, color="FF0000" if rec.reserve_required > 0 else "008000")
    ws.cell(row=7, column=3, value=rec.reserve_required).number_format = '#,##0'
    ws.cell(row=7, column=3).font = Font(bold=True, color="FF0000" if rec.reserve_required > 0 else "008000")

    # --- Sheet 5: Journal Entry ---
    ws = wb.create_sheet("Journal Entry")
    _write_bilingual_header(ws, 1, en["journal_entry"], ar["journal_entry"], is_title=True)
    
    if rec.reserve_required > 0:
        ws.cell(row=3, column=1, value=en["account"]).font = Font(bold=True)
        ws.cell(row=3, column=3, value=en["amount"]).font = Font(bold=True)
        
        ws.cell(row=4, column=1, value=en["dr_retained"])
        ws.cell(row=4, column=2, value=ar["dr_retained"]).alignment = Alignment(horizontal="right")
        ws.cell(row=4, column=3, value=rec.reserve_required).number_format = '#,##0'
        
        ws.cell(row=5, column=1, value=en["cr_reserve"])
        ws.cell(row=5, column=2, value=ar["cr_reserve"]).alignment = Alignment(horizontal="right")
        ws.cell(row=5, column=3, value=rec.reserve_required).number_format = '#,##0'
    else:
        ws.cell(row=3, column=1, value=en["note_compliant"])
        ws.cell(row=3, column=2, value=ar["note_compliant"]).alignment = Alignment(horizontal="right")

    # --- Sheet 6: Loan-Level ---
    ws = wb.create_sheet("Loan-Level")
    _write_bilingual_header(ws, 1, en["loan_level"], ar["loan_level"], is_title=True)
    
    loans_df = pd.DataFrame([{
        "Loan ID": l.loan_id,
        "Segment": l.segment.value,
        "Balance": l.outstanding_balance,
        "DPD": l.dpd,
        "Rating": l.internal_rating or ""
    } for l in portfolio.loans])
    
    for r_idx, row in enumerate(dataframe_to_rows(loans_df, index=False, header=True), start=3):
        for c_idx, value in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=value)
            if r_idx == 3:
                cell.font = Font(bold=True)

    wb.save(output_path)