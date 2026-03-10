"""
Intelli-Credit: PDF Document Parser (v2 - FIXED)
Fixes:
  - Total Equity now reads "Total Equity / Net Worth" line correctly
  - Interest Expense reads P&L line, skips note numbers & cash-flow "paid" line  
  - Risk flags no longer fire on "no fraud", "no NPA" from clean auditor report
  - Amount extraction skips leading note reference numbers (e.g. "20 2.85 2.62")
"""

import re
import pdfplumber
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class FinancialData:
    company_name: str = "Unknown Company"
    revenue: Optional[float] = None
    net_profit: Optional[float] = None
    ebitda: Optional[float] = None
    interest_expense: Optional[float] = None
    depreciation: Optional[float] = None
    total_assets: Optional[float] = None
    total_liabilities: Optional[float] = None
    total_equity: Optional[float] = None
    current_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    cash_and_equivalents: Optional[float] = None
    inventory: Optional[float] = None
    receivables: Optional[float] = None
    total_debt: Optional[float] = None
    long_term_debt: Optional[float] = None
    operating_cash_flow: Optional[float] = None
    capex: Optional[float] = None
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    net_profit_margin: Optional[float] = None
    debt_service_coverage: Optional[float] = None
    interest_coverage: Optional[float] = None
    return_on_assets: Optional[float] = None
    risk_flags: list = field(default_factory=list)
    legal_mentions: int = 0
    fraud_keywords: int = 0
    negative_sentiment_count: int = 0
    raw_text: str = ""
    pages_parsed: int = 0
    extraction_confidence: float = 0.0


def _amount_from_line(line: str) -> Optional[float]:
    """Extract first INR amount, skipping leading note numbers like '20 2.85'."""
    cleaned = re.sub(r'^\s*\d{1,2}\s+', '', line.strip())
    for pat in [
        r'(?:rs\.?\s*|Rs\.?\s*|INR\s*)([\d,]+(?:\.\d+)?)',
        r'\b([\d,]+\.\d+)\s*(?:cr(?:ores?)?|lakh|lac)\b',
        r'\b(\d{1,4}\.\d{2})\b',
    ]:
        m = re.search(pat, cleaned, re.IGNORECASE)
        if m:
            try:
                val = float(m.group(1).replace(',', ''))
            except ValueError:
                continue
            if val > 100000:
                continue
            if re.search(r'lakh|lac', line, re.IGNORECASE):
                val /= 100
            elif re.search(r'\bmn\b|million', line, re.IGNORECASE):
                val /= 10
            return round(val, 2)
    return None


def _best_match(lines, must, prefer=None, exclude=None) -> Optional[float]:
    hits = []
    for line in lines:
        ll = line.lower()
        if not any(k in ll for k in must):
            continue
        if exclude and any(k in ll for k in exclude):
            continue
        val = _amount_from_line(line)
        if val is None:
            continue
        score = sum(1 for k in (prefer or []) if k in ll)
        hits.append((score, val))
    if not hits:
        return None
    hits.sort(key=lambda x: -x[0])
    return hits[0][1]


HARD_RISK_PHRASES = [
    "classified as npa", "account classified as", "non performing asset declared",
    "fraud has been committed", "fraud detected", "case of fraud",
    "fir has been filed", "winding up petition", "insolvency petition",
    "admitted to nclt", "wilful defaulter", "demand notice issued",
    "penalty of rs", "penalty imposed", "circular trading detected",
    "show cause notice issued", "attachment order",
    "loan account overdue", "emi overdue", "restructured loan",
]
WARNING_PHRASES = [
    "going concern", "material uncertainty", "qualified opinion",
    "adverse opinion", "emphasis of matter", "significant doubt",
    "impairment loss", "write-off of rs", "provision for bad debts",
]
POSITIVE_PHRASES = [
    "unqualified", "clean audit", "regular filer", "no dues",
    "no default", "no fraud", "no npa", "no litigation", "no overdue",
    "strong growth", "revenue growth", "profit increased", "new order",
    "contract awarded", "iso certified", "export order",
    "no loan restructuring", "not defaulted",
]
LEGAL_KEYWORDS = ["court", "tribunal", "arbitration", "suit", "fir", "chargesheet"]
FRAUD_KEYWORDS = ["fraud has been", "misappropriation", "embezzlement",
                  "siphoning", "diversion of funds"]
NEGATIVE_WORDS = ["loss", "decline", "decrease", "negative", "deficit",
                  "impairment", "write-off", "stressed", "subdued", "challenging"]
COMPANY_PATTERNS = [
    r"([A-Z][A-Za-z\s]+(?:Limited|Ltd\.?|Private Limited|Pvt\.?\s*Ltd\.?|LLP|Inc\.?|Corp\.?))",
    r"annual\s+report\s+of\s+([A-Z][A-Za-z\s&]+)",
]


class PDFParser:
    def parse(self, pdf_path: str) -> FinancialData:
        data = FinancialData()
        all_text = []
        try:
            with pdfplumber.open(pdf_path) as pdf:
                data.pages_parsed = len(pdf.pages)
                for page in pdf.pages:
                    text = page.extract_text() or ""
                    all_text.append(text)
                    for table in (page.extract_tables() or []):
                        for row in table:
                            if row:
                                all_text.append(" ".join(str(c) for c in row if c))
        except Exception as e:
            data.risk_flags.append(f"PDF parse error: {str(e)}")
            return data

        full_text = "\n".join(all_text)
        data.raw_text = full_text[:5000]
        lines = [l.strip() for l in full_text.splitlines() if l.strip()]

        self._extract_company_name(full_text, lines, data)
        self._extract_financials(lines, data)
        self._extract_risk_flags(full_text, data)
        self._compute_ratios(data)
        self._compute_confidence(data)
        return data

    def _extract_company_name(self, text, lines, data):
        for line in lines[:30]:
            for pat in COMPANY_PATTERNS:
                m = re.search(pat, line, re.IGNORECASE)
                if m:
                    name = m.group(1).strip()
                    if 5 < len(name) < 80:
                        data.company_name = name
                        return
        for line in lines[:20]:
            if len(line) > 10 and line == line.upper() and not line.isdigit():
                data.company_name = line.title()
                return

    def _extract_financials(self, lines, data):
        data.revenue = _best_match(lines,
            must=["revenue from operations", "net sales", "turnover"],
            prefer=["revenue from operations", "net sales"],
            exclude=["growth", "cagr", "%", "estimated", "industry", "total income"])

        data.net_profit = _best_match(lines,
            must=["profit after tax", "net profit", "pat"],
            prefer=["profit after tax", "pat"],
            exclude=["margin", "%", "growth", "return", "ebitda"])

        data.ebitda = _best_match(lines,
            must=["ebitda"],
            prefer=["ebitda (pbt", "ebitda (pbdt"],
            exclude=["margin", "%"])

        # KEY FIX: skip "paid", "add:", "coverage" lines — only take P&L expense line
        data.interest_expense = _best_match(lines,
            must=["finance cost", "interest expense"],
            prefer=["finance costs /", "finance costs", "interest expense"],
            exclude=["paid", "coverage", "ebitda", "add: finance", "add:"])

        data.depreciation = _best_match(lines,
            must=["depreciation"],
            prefer=["depreciation and amortisation", "depreciation &"],
            exclude=["%", "growth"])

        data.total_assets = _best_match(lines,
            must=["total assets"],
            prefer=["total assets"],
            exclude=["non-current", "current assets", "%", "fixed"])

        data.total_liabilities = _best_match(lines,
            must=["total liabilit"],
            prefer=["total liabilities"],
            exclude=["current liabilities", "non-current"])

        # KEY FIX: must match "total equity" or "net worth" — NOT just "equity"
        data.total_equity = _best_match(lines,
            must=["total equity", "net worth"],
            prefer=["total equity", "net worth"],
            exclude=["return on equity", "roe", "%", "growing equity",
                     "promoter", "100%", "shareholder"])

        data.current_assets = _best_match(lines,
            must=["total current assets"],
            prefer=["total current assets"])

        data.current_liabilities = _best_match(lines,
            must=["total current liabilit"],
            prefer=["total current liabilit"])

        data.cash_and_equivalents = _best_match(lines,
            must=["cash and cash equivalents", "closing cash"],
            prefer=["closing cash and cash equivalents", "closing cash"],
            exclude=["opening", "increase", "decrease", "net increase"])

        data.total_debt = _best_match(lines,
            must=["total debt", "total borrowing"],
            prefer=["total debt", "total borrowing"],
            exclude=["long term", "short term", "repay", "sanctioned"])

        if data.total_debt is None:
            for line in lines:
                ll = line.lower()
                if "long-term" in ll and "short-term" in ll and "borrowing" in ll:
                    val = _amount_from_line(line)
                    if val:
                        data.total_debt = val
                        break

        data.long_term_debt = _best_match(lines,
            must=["long term borrowing", "long-term borrowing", "non-current borrowing"],
            exclude=["total", "short"])

        data.operating_cash_flow = _best_match(lines,
            must=["net cash from operating", "cash from operating activities",
                  "net cash generated from operating"],
            prefer=["net cash from operating activities"])

        data.capex = _best_match(lines,
            must=["purchase of fixed assets", "purchase of property",
                  "capital expenditure", "capex"],
            prefer=["purchase of fixed assets", "capital expenditure"])

        data.inventory = _best_match(lines,
            must=["inventories", "stock-in-trade"],
            prefer=["inventories"])

        data.receivables = _best_match(lines,
            must=["trade receivables", "debtors"],
            prefer=["trade receivables"])

    def _extract_risk_flags(self, text, data):
        tl = text.lower()
        for phrase in HARD_RISK_PHRASES + WARNING_PHRASES:
            if phrase in tl:
                data.risk_flags.append(phrase.title())
        for kw in LEGAL_KEYWORDS:
            data.legal_mentions += tl.count(kw)
        for kw in FRAUD_KEYWORDS:
            data.fraud_keywords += tl.count(kw)
        for kw in NEGATIVE_WORDS:
            data.negative_sentiment_count += tl.count(kw)

    def _compute_ratios(self, data):
        try:
            if data.total_debt and data.total_equity and data.total_equity > 0:
                data.debt_to_equity = round(data.total_debt / data.total_equity, 2)
        except: pass
        try:
            if data.current_assets and data.current_liabilities and data.current_liabilities > 0:
                data.current_ratio = round(data.current_assets / data.current_liabilities, 2)
        except: pass
        try:
            if data.net_profit and data.revenue and data.revenue > 0:
                data.net_profit_margin = round((data.net_profit / data.revenue) * 100, 2)
        except: pass
        try:
            if data.ebitda and data.interest_expense and data.interest_expense > 0:
                data.interest_coverage = round(data.ebitda / data.interest_expense, 2)
            elif data.net_profit and data.interest_expense and data.interest_expense > 0:
                data.interest_coverage = round(
                    (data.net_profit + data.interest_expense) / data.interest_expense, 2)
        except: pass
        try:
            if data.net_profit and data.total_assets and data.total_assets > 0:
                data.return_on_assets = round((data.net_profit / data.total_assets) * 100, 2)
        except: pass
        try:
            if data.operating_cash_flow and data.total_debt and data.total_debt > 0:
                data.debt_service_coverage = round(
                    data.operating_cash_flow / (data.total_debt * 0.1), 2)
        except: pass

    def _compute_confidence(self, data):
        key_fields = ["revenue", "net_profit", "total_assets", "total_debt",
                      "current_assets", "current_liabilities", "total_equity"]
        found = sum(1 for f in key_fields if getattr(data, f) is not None)
        data.extraction_confidence = round((found / len(key_fields)) * 100, 1)


def summarise(data: FinancialData) -> dict:
    def fmt(v):
        return f"Rs.{v:,.2f} Cr" if v is not None else "Not found"
    return {
        "company_name": data.company_name,
        "pages_parsed": data.pages_parsed,
        "extraction_confidence": f"{data.extraction_confidence}%",
        "income_statement": {
            "Revenue":          fmt(data.revenue),
            "Net Profit":       fmt(data.net_profit),
            "EBITDA":           fmt(data.ebitda),
            "Interest Expense": fmt(data.interest_expense),
            "Depreciation":     fmt(data.depreciation),
        },
        "balance_sheet": {
            "Total Assets":        fmt(data.total_assets),
            "Total Liabilities":   fmt(data.total_liabilities),
            "Total Equity":        fmt(data.total_equity),
            "Current Assets":      fmt(data.current_assets),
            "Current Liabilities": fmt(data.current_liabilities),
            "Total Debt":          fmt(data.total_debt),
            "Cash & Equivalents":  fmt(data.cash_and_equivalents),
            "Inventory":           fmt(data.inventory),
            "Receivables":         fmt(data.receivables),
        },
        "cash_flow": {
            "Operating Cash Flow": fmt(data.operating_cash_flow),
            "Capex":               fmt(data.capex),
        },
        "ratios": {
            "Debt to Equity":    str(data.debt_to_equity)         if data.debt_to_equity    else "N/A",
            "Current Ratio":     str(data.current_ratio)          if data.current_ratio     else "N/A",
            "Net Profit Margin": f"{data.net_profit_margin}%"     if data.net_profit_margin else "N/A",
            "Interest Coverage": str(data.interest_coverage)      if data.interest_coverage else "N/A",
            "Return on Assets":  f"{data.return_on_assets}%"      if data.return_on_assets  else "N/A",
            "DSCR":              str(data.debt_service_coverage)  if data.debt_service_coverage else "N/A",
        },
        "risk_flags":               data.risk_flags,
        "legal_mentions":           data.legal_mentions,
        "fraud_keywords":           data.fraud_keywords,
        "negative_sentiment_count": data.negative_sentiment_count,
    }


