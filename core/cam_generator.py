"""
Intelli-Credit: Credit Appraisal Memo (CAM) Generator
Produces a professional Word document following banking CAM standards.
"""

import os
from datetime import datetime
from docx import Document
from docx.shared import Pt, RGBColor, Inches, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

from core.pdf_parser import FinancialData, summarise
from core.risk_scorer import CreditDecision


# ── Color palette ─────────────────────────────────────────────────────────────
NAVY      = RGBColor(0x0D, 0x1B, 0x4B)
GOLD      = RGBColor(0xF5, 0x9E, 0x0B)
WHITE     = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT_BG  = RGBColor(0xF0, 0xF4, 0xFF)
GREEN     = RGBColor(0x10, 0xB9, 0x81)
RED_C     = RGBColor(0xEF, 0x44, 0x44)
AMBER     = RGBColor(0xF5, 0x9E, 0x0B)
DARK_GRAY = RGBColor(0x1E, 0x29, 0x3B)


def _set_cell_bg(cell, hex_color: str):
    """Set table cell background color."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def _add_heading(doc: Document, text: str, level: int = 1):
    """Add a styled section heading."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run(text)
    run.font.bold = True
    run.font.size = Pt(14 if level == 1 else 12)
    run.font.color.rgb = NAVY
    if level == 1:
        # Add bottom border
        pPr = p._p.get_or_add_pPr()
        pBdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), "F59E0B")
        pBdr.append(bottom)
        pPr.append(pBdr)
    return p


def _add_kv_table(doc: Document, data: dict, header_color: str = "0D1B4B"):
    """Add a two-column key-value table."""
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    hdr = table.rows[0].cells
    _set_cell_bg(hdr[0], header_color)
    _set_cell_bg(hdr[1], header_color)
    for i, label in enumerate(["Item", "Value"]):
        run = hdr[i].paragraphs[0].add_run(label)
        run.font.bold = True
        run.font.color.rgb = WHITE
        run.font.size = Pt(10)

    for key, val in data.items():
        row = table.add_row().cells
        _set_cell_bg(row[0], "F0F4FF")
        p0 = row[0].paragraphs[0]
        r0 = p0.add_run(str(key))
        r0.font.bold = True
        r0.font.size = Pt(10)
        r0.font.color.rgb = DARK_GRAY
        row[1].paragraphs[0].add_run(str(val)).font.size = Pt(10)

    doc.add_paragraph()
    return table


def generate_cam(
    financial_data: FinancialData,
    decision: CreditDecision,
    output_path: str,
    qualitative_notes: str = "",
    applicant_name: str = "",
    requested_limit: float = 10.0,
) -> str:
    """Generate a full Credit Appraisal Memo and save as .docx."""

    doc = Document()

    # ── Page margins ──────────────────────────────────────────────────────────
    for section in doc.sections:
        section.top_margin    = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin   = Cm(2.5)
        section.right_margin  = Cm(2.5)

    # ── Header banner ─────────────────────────────────────────────────────────
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = banner.rows[0].cells[0]
    _set_cell_bg(cell, "0D1B4B")
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = p.add_run("INTELLI-CREDIT\n")
    r1.font.bold = True
    r1.font.size = Pt(22)
    r1.font.color.rgb = WHITE
    r2 = p.add_run("CREDIT APPRAISAL MEMORANDUM (CAM)")
    r2.font.bold = True
    r2.font.size = Pt(13)
    r2.font.color.rgb = GOLD
    doc.add_paragraph()

    # ── Cover info ────────────────────────────────────────────────────────────
    company = applicant_name or financial_data.company_name
    cover = {
        "Applicant":         company,
        "Date of Assessment": datetime.now().strftime("%d %B %Y"),
        "Requested Limit":   f"₹{requested_limit:.2f} Crore",
        "Recommended Limit": f"₹{decision.recommended_limit_cr:.2f} Crore",
        "Decision":          decision.decision,
        "Risk Grade":        decision.risk_grade,
        "Overall Score":     f"{decision.overall_score} / 100",
        "Interest Rate":     f"{decision.interest_rate}% p.a. (Base {9.0}% + Risk Premium {decision.risk_premium}%)",
        "Prepared by":       "Intelli-Credit AI Engine",
    }
    _add_heading(doc, "COVER PAGE", 1)
    _add_kv_table(doc, cover)

    # Decision highlight box
    dec_color = {"Approved": "10B981", "Approved with Caution": "F59E0B", "Rejected": "EF4444"}
    color = dec_color.get(decision.decision, "1E293B")
    dec_table = doc.add_table(rows=1, cols=1)
    dcell = dec_table.rows[0].cells[0]
    _set_cell_bg(dcell, color)
    dp = dcell.paragraphs[0]
    dp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    dr = dp.add_run(f"DECISION:  {decision.decision.upper()}  |  GRADE: {decision.risk_grade}  |  SCORE: {decision.overall_score}/100")
    dr.font.bold = True
    dr.font.size = Pt(13)
    dr.font.color.rgb = WHITE
    doc.add_paragraph()

    # ── Section 1: Company Overview ───────────────────────────────────────────
    _add_heading(doc, "1.  COMPANY OVERVIEW", 1)
    overview = {
        "Company Name":        company,
        "Pages Analysed":      str(financial_data.pages_parsed),
        "Extraction Confidence": f"{financial_data.extraction_confidence}%",
        "Document Risk Flags": ", ".join(financial_data.risk_flags) if financial_data.risk_flags else "None detected",
        "Legal Mentions":      str(financial_data.legal_mentions),
        "Fraud-Related Keywords": str(financial_data.fraud_keywords),
    }
    _add_kv_table(doc, overview)

    # ── Section 2: Financial Summary ──────────────────────────────────────────
    _add_heading(doc, "2.  FINANCIAL SUMMARY", 1)
    summary = summarise(financial_data)

    _add_heading(doc, "2a.  Income Statement", 2)
    _add_kv_table(doc, summary["income_statement"])

    _add_heading(doc, "2b.  Balance Sheet", 2)
    _add_kv_table(doc, summary["balance_sheet"])

    _add_heading(doc, "2c.  Cash Flow", 2)
    _add_kv_table(doc, summary["cash_flow"])

    _add_heading(doc, "2d.  Key Financial Ratios", 2)
    _add_kv_table(doc, summary["ratios"])

    # ── Section 3: Five Cs of Credit ──────────────────────────────────────────
    _add_heading(doc, "3.  FIVE Cs OF CREDIT — SCORING", 1)

    # Score summary table
    score_table = doc.add_table(rows=1, cols=4)
    score_table.style = "Table Grid"
    score_table.alignment = WD_TABLE_ALIGNMENT.LEFT
    hdr_row = score_table.rows[0].cells
    for i, h in enumerate(["Credit Parameter", "Weight", "Score (/100)", "Weighted Score"]):
        _set_cell_bg(hdr_row[i], "0D1B4B")
        r = hdr_row[i].paragraphs[0].add_run(h)
        r.font.bold = True
        r.font.color.rgb = WHITE
        r.font.size = Pt(10)

    for c in decision.five_cs:
        row = score_table.add_row().cells
        _set_cell_bg(row[0], "F0F4FF")
        row[0].paragraphs[0].add_run(c.name).font.size = Pt(10)
        row[1].paragraphs[0].add_run(f"{int(c.weight*100)}%").font.size = Pt(10)
        score_run = row[2].paragraphs[0].add_run(str(c.score))
        score_run.font.size = Pt(10)
        score_run.font.bold = True
        score_run.font.color.rgb = GREEN if c.score >= 65 else (AMBER if c.score >= 50 else RED_C)
        row[3].paragraphs[0].add_run(str(round(c.weighted_score, 1))).font.size = Pt(10)

    # Total row
    tot_row = score_table.add_row().cells
    _set_cell_bg(tot_row[0], "0D1B4B")
    _set_cell_bg(tot_row[1], "0D1B4B")
    _set_cell_bg(tot_row[2], "0D1B4B")
    _set_cell_bg(tot_row[3], "0D1B4B")
    tr = tot_row[0].paragraphs[0].add_run("OVERALL SCORE")
    tr.font.bold = True; tr.font.color.rgb = WHITE; tr.font.size = Pt(10)
    tot_row[1].paragraphs[0].add_run("100%").font.color.rgb = WHITE
    ts = tot_row[2].paragraphs[0].add_run(str(decision.overall_score))
    ts.font.bold = True; ts.font.color.rgb = GOLD; ts.font.size = Pt(11)
    tot_row[3].paragraphs[0].add_run(str(decision.overall_score)).font.color.rgb = WHITE
    doc.add_paragraph()

    # Detailed Five Cs breakdown
    for c in decision.five_cs:
        _add_heading(doc, f"3{'abcde'[decision.five_cs.index(c)]}.  {c.name}  —  Score: {c.score}/100", 2)
        if c.factors:
            doc.add_paragraph("Positive Factors:").runs[0].font.bold = True
            for f in c.factors:
                p = doc.add_paragraph(f"✓  {f}", style="List Bullet")
                p.runs[0].font.color.rgb = GREEN
                p.runs[0].font.size = Pt(10)
        if c.deductions:
            doc.add_paragraph("Concerns / Deductions:").runs[0].font.bold = True
            for d in c.deductions:
                p = doc.add_paragraph(f"✗  {d}", style="List Bullet")
                p.runs[0].font.color.rgb = RED_C
                p.runs[0].font.size = Pt(10)
        doc.add_paragraph()

    # ── Section 4: Risk Assessment ────────────────────────────────────────────
    _add_heading(doc, "4.  RISK ASSESSMENT", 1)
    if decision.key_strengths:
        _add_heading(doc, "Key Strengths", 2)
        for s in decision.key_strengths:
            p = doc.add_paragraph(f"✓  {s}", style="List Bullet")
            p.runs[0].font.color.rgb = GREEN
            p.runs[0].font.size = Pt(10)

    if decision.key_concerns:
        _add_heading(doc, "Key Concerns", 2)
        for c in decision.key_concerns:
            p = doc.add_paragraph(f"⚠  {c}", style="List Bullet")
            p.runs[0].font.color.rgb = RED_C
            p.runs[0].font.size = Pt(10)

    if decision.rejection_reasons:
        _add_heading(doc, "Rejection Reasons", 2)
        for r in decision.rejection_reasons:
            p = doc.add_paragraph(f"✗  {r}", style="List Bullet")
            p.runs[0].font.color.rgb = RED_C
            p.runs[0].font.bold = True
            p.runs[0].font.size = Pt(10)
    doc.add_paragraph()

    # ── Section 5: Qualitative Notes ─────────────────────────────────────────
    if qualitative_notes.strip():
        _add_heading(doc, "5.  QUALITATIVE INPUTS (Credit Officer)", 1)
        p = doc.add_paragraph(qualitative_notes)
        p.runs[0].font.size = Pt(10)
        p.runs[0].font.color.rgb = DARK_GRAY
        doc.add_paragraph()

    # ── Section 6: Recommendation ─────────────────────────────────────────────
    _add_heading(doc, "6.  FINAL RECOMMENDATION", 1)

    rec_data = {
        "Decision":              decision.decision,
        "Risk Grade":            decision.risk_grade,
        "Overall Risk Score":    f"{decision.overall_score} / 100",
        "Requested Limit":       f"₹{requested_limit:.2f} Crore",
        "Recommended Limit":     f"₹{decision.recommended_limit_cr:.2f} Crore",
        "Interest Rate":         f"{decision.interest_rate}% p.a.",
        "Risk Premium Applied":  f"+{decision.risk_premium}% over base rate",
        "Conditions Precedent":  "Subject to credit committee approval and legal due diligence",
    }
    _add_kv_table(doc, rec_data)

    # Explanation paragraph
    _add_heading(doc, "AI Explanation of Decision", 2)
    exp_p = doc.add_paragraph(decision.explanation)
    exp_p.runs[0].font.size = Pt(9.5)
    exp_p.runs[0].font.color.rgb = DARK_GRAY
    doc.add_paragraph()

    # ── Footer disclaimer ─────────────────────────────────────────────────────
    disc_table = doc.add_table(rows=1, cols=1)
    dcell = disc_table.rows[0].cells[0]
    _set_cell_bg(dcell, "0D1B4B")
    dp = dcell.paragraphs[0]
    dp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    dr = dp.add_run(
        "CONFIDENTIAL — For internal use only. This CAM is AI-generated and must be reviewed by a "
        "qualified credit officer. Intelli-Credit AI does not replace the judgment of authorized banking personnel."
    )
    dr.font.size = Pt(8)
    dr.font.color.rgb = RGBColor(0xCA, 0xDC, 0xFC)
    dr.font.italic = True

    doc.save(output_path)
    return output_path
