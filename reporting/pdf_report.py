import json
import os
import tempfile
import urllib.request
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import arabic_reshaper
from bidi.algorithm import get_display

from core.models import ECLResult, ReconciliationResult, Portfolio

def _ar(text: str) -> str:
    """Reshape and bidi-format Arabic text for ReportLab."""
    if not text: return ""
    reshaped = arabic_reshaper.reshape(text)
    return get_display(reshaped)

def _load_i18n(lang: str) -> dict:
    path = Path(__file__).parent / "i18n" / f"{lang}.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def _get_arabic_font() -> str:
    """Downloads and registers a free Arabic font (Amiri) if not already available."""
    font_name = "Amiri"
    font_path = os.path.join(tempfile.gettempdir(), "Amiri-Regular.ttf")
    
    if not os.path.exists(font_path):
        # Download from Google Fonts
        url = "https://github.com/google/fonts/raw/main/ofl/amiri/Amiri-Regular.ttf"
        try:
            urllib.request.urlretrieve(url, font_path)
        except Exception as e:
            print(f"Warning: Could not download Arabic font. Arabic text may be invisible. Error: {e}")
            return "Helvetica" # Fallback
            
    try:
        pdfmetrics.registerFont(TTFont(font_name, font_path))
        return font_name
    except Exception:
        return "Helvetica"

def generate_pdf_report(portfolio: Portfolio, ecl: ECLResult, rec: ReconciliationResult, output_buffer):
    en = _load_i18n("en")
    ar = _load_i18n("ar")
    
    ar_font = _get_arabic_font()
    
    # Create a temporary file to write the PDF to
    temp_fd, temp_path = tempfile.mkstemp(suffix=".pdf")
    os.close(temp_fd)
    
    try:
        doc = SimpleDocTemplate(temp_path, pagesize=A4, rightMargin=30, leftMargin=30, topMargin=30, bottomMargin=30)
        styles = getSampleStyleSheet()
        
        # Custom styles (using the Arabic font where needed)
        style_title = ParagraphStyle('Title2', parent=styles['Heading1'], alignment=1, fontSize=16, spaceAfter=20)
        style_h2 = ParagraphStyle('H2', parent=styles['Heading2'], spaceAfter=10)
        style_ar = ParagraphStyle('AR', parent=styles['Normal'], alignment=2, fontName=ar_font, fontSize=12, spaceAfter=10)
        
        elements = []
        
        # --- Cover Page ---
        elements.append(Paragraph(en["title"], style_title))
        elements.append(Paragraph(_ar(ar["title"]), style_ar))
        elements.append(Spacer(1, 20))
        
        elements.append(Paragraph(f"{en['reporting_date']}: {portfolio.reporting_date}", styles['Normal']))
        elements.append(Paragraph(f"{en['jurisdiction']}: {rec.jurisdiction}", styles['Normal']))
        elements.append(Paragraph(f"{en['rule_version']}: {rec.rule_version}", styles['Normal']))
        elements.append(PageBreak())
        
        # --- Executive Summary & ECL ---
        elements.append(Paragraph(en["executive_summary"], style_h2))
        elements.append(Paragraph(_ar(ar["executive_summary"]), style_ar))
        elements.append(Spacer(1, 10))
        
        # ECL Table
        data = [
            [en["stage"], en["exposure"], en["ecl"], en["coverage"]],
            [en["stage_1"], f"{ecl.stage_1_exposure:,.0f}", f"{ecl.stage_1_ecl:,.0f}", f"{(ecl.stage_1_ecl/ecl.stage_1_exposure*100) if ecl.stage_1_exposure else 0:.2f}%"],
            [en["stage_2"], f"{ecl.stage_2_exposure:,.0f}", f"{ecl.stage_2_ecl:,.0f}", f"{(ecl.stage_2_ecl/ecl.stage_2_exposure*100) if ecl.stage_2_exposure else 0:.2f}%"],
            [en["stage_3"], f"{ecl.stage_3_exposure:,.0f}", f"{ecl.stage_3_ecl:,.0f}", f"{(ecl.stage_3_ecl/ecl.stage_3_exposure*100) if ecl.stage_3_exposure else 0:.2f}%"],
        ]
        t = Table(data, colWidths=[2*inch, 1.5*inch, 1.5*inch, 1*inch])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#D9E1F2")),
            ('TEXTCOLOR', (0,0), (-1,0), colors.black),
            ('ALIGN', (1,0), (-1,-1), 'RIGHT'),
            ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
            ('BOTTOMPADDING', (0,0), (-1,0), 8),
            ('GRID', (0,0), (-1,-1), 1, colors.grey),
        ]))
        elements.append(t)
        elements.append(PageBreak())
        
        # --- CBUAE Reconciliation ---
        elements.append(Paragraph(en["cbuae_recon"], style_h2))
        elements.append(Paragraph(_ar(ar["cbuae_recon"]), style_ar))
        elements.append(Spacer(1, 10))
        
        rec_data = [
            [en["credit_rwa"], f"AED {rec.credit_rwa:,.0f}"],
            [en["cbuae_gp"], f"AED {rec.regulatory_provision:,.0f}"],
            [en["ifrs9_s1s2"], f"AED {rec.ifrs9_stage_1_2_ecl:,.0f}"],
            [en["reserve_required"], f"AED {rec.reserve_required:,.0f}"],
        ]
        t2 = Table(rec_data, colWidths=[3.5*inch, 2.5*inch])
        t2.setStyle(TableStyle([
            ('FONTNAME', (0,0), (-1,-1), 'Helvetica'),
            ('FONTNAME', (0,-1), (-1,-1), 'Helvetica-Bold'), # bold last row
            ('ALIGN', (1,0), (1,-1), 'RIGHT'),
            ('GRID', (0,0), (-1,-1), 1, colors.grey),
            ('BACKGROUND', (0,-1), (-1,-1), colors.HexColor("#FFC7CE") if rec.reserve_required > 0 else colors.HexColor("#C6EFCE")),
        ]))
        elements.append(t2)
        elements.append(Spacer(1, 20))
        
        # --- Journal Entry ---
        elements.append(Paragraph(en["journal_entry"], style_h2))
        elements.append(Paragraph(_ar(ar["journal_entry"]), style_ar))
        elements.append(Spacer(1, 10))
        
        if rec.reserve_required > 0:
            je_data = [
                [en["account"], en["amount"]],
                [en["dr_retained"], f"{rec.reserve_required:,.0f}"],
                [en["cr_reserve"], f"({rec.reserve_required:,.0f})"],
            ]
            t3 = Table(je_data, colWidths=[4.5*inch, 1.5*inch])
            t3.setStyle(TableStyle([
                ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
                ('ALIGN', (1,0), (1,-1), 'RIGHT'),
                ('GRID', (0,0), (-1,-1), 1, colors.grey),
            ]))
            elements.append(t3)
        else:
            elements.append(Paragraph(en["note_compliant"], styles['Normal']))
            elements.append(Paragraph(_ar(ar["note_compliant"]), style_ar))
            
        # Build the PDF to the temp file
        doc.build(elements)
        
        # Read the generated file back into the BytesIO buffer for Streamlit
        with open(temp_path, "rb") as f:
            output_buffer.write(f.read())
            
    finally:
        # Clean up the temp file
        if os.path.exists(temp_path):
            os.remove(temp_path)