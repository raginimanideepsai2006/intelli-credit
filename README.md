# Intelli-Credit — AI-Powered Credit Risk Analyzer
### Hackathon 2026 | Team: Vinay Barrenkula · Manideepsai · Nithin Reddy

---

## What It Does
Intelli-Credit is an AI-powered Credit Decisioning Engine that:
1. **Parses financial PDF documents** (annual reports, financial statements, bank statements)
2. **Extracts key financials** — Revenue, Net Profit, EBITDA, Total Assets, Debt, Equity, Ratios
3. **Scores the Five Cs of Credit** — Character, Capacity, Capital, Collateral, Conditions
4. **Detects risk flags** — legal mentions, fraud keywords, going concern issues
5. **Generates a full CAM report** — professional Word document with all findings
6. **Recommends** loan amount, interest rate, and explains why

---

## Project Structure

```
intellicredit/
├── app.py                  ← Flask web server (main entry point)
├── requirements.txt
├── core/
│   ├── pdf_parser.py       ← PDF document parser (pdfplumber-based)
│   ├── risk_scorer.py      ← Five Cs ML risk scoring engine
│   └── cam_generator.py    ← CAM Word document generator
├── templates/
│   └── index.html          ← Full web UI frontend
├── uploads/                ← Temporary PDF uploads (auto-cleaned)
└── reports/                ← Generated CAM .docx files
```

---

## How to Run

### 1. Install dependencies
```bash
pip install flask pdfplumber python-docx scikit-learn pandas numpy
```

### 2. Start the server
```bash
cd intellicredit
python app.py
```

### 3. Open in browser
```
http://localhost:5000
```

---

## How to Use

1. **Upload** a company financial report PDF
2. **(Optional)** Enter company name, requested loan limit (₹ Crore)
3. **(Optional)** Add qualitative notes: factory observations, DD findings
4. Click **Analyze Document**
5. View the **Five Cs scoring**, financials, risk flags, and AI explanation
6. **Download the CAM report** (.docx)

---

## Five Cs Scoring Weights

| C | Weight | What it measures |
|---|--------|-----------------|
| **Character**  | 25% | Integrity, legal history, fraud signals, management quality |
| **Capacity**   | 30% | Cash flows, DSCR, interest coverage, profit margins |
| **Capital**    | 20% | Leverage (D/E), net worth, ROA |
| **Collateral** | 15% | Asset coverage, liquidity (current ratio) |
| **Conditions** | 10% | Sector outlook, macro factors, document sentiment |

### Decision Thresholds
- **≥ 64 points** → Approved
- **48–63 points** → Approved with Caution
- **< 48 points** → Rejected

---

## Sample Output
```
Company: ABC Manufacturing Pvt Ltd
Pages Parsed: 45
Extraction Confidence: 71.4%

Decision: APPROVED WITH CAUTION
Risk Grade: BB
Overall Score: 59/100
Recommended Limit: ₹6.0 Cr (vs ₹10 Cr requested)
Interest Rate: 11.25% p.a. (Base 9% + Risk Premium 2.25%)

Five Cs:
  Character  : 70/100 — Minor legal mentions detected
  Capacity   : 52/100 — Interest coverage borderline at 1.8x
  Capital    : 65/100 — D/E ratio of 1.4x (moderate)
  Collateral : 60/100 — Asset coverage 1.5x of requested limit
  Conditions : 55/100 — Sector headwinds mentioned in document
```

---

## Technology Stack

| Layer | Technology |
|-------|-----------|
| Frontend | HTML5, CSS3, Vanilla JS (single-page, no framework needed) |
| Backend | Python 3.11 + Flask |
| PDF Parsing | pdfplumber |
| Risk Scoring | Rule-based ML with explainable scoring |
| CAM Generation | python-docx |

---

## India-Specific Features
- GSTR-2A vs 3B terminology in risk flags
- Detects: NCLT, NPA, Wilful Defaulter, Going Concern
- Amount unit detection: Crore, Lakh, Million
- Context-aware extraction for Indian financial report formats
