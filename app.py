"""
Intelli-Credit: Flask Backend
Serves the web UI and handles document upload + analysis API.
"""

import os
import sys
import json
import uuid
from datetime import datetime
from flask import Flask, request, jsonify, render_template, send_file

# Ensure core modules are importable
sys.path.insert(0, os.path.dirname(__file__))

from core.pdf_parser import PDFParser, summarise
from core.risk_scorer import RiskScorer
from core.cam_generator import generate_cam

app = Flask(__name__)
app.config["UPLOAD_FOLDER"] = os.path.join(os.path.dirname(__file__), "uploads")
app.config["REPORTS_FOLDER"] = os.path.join(os.path.dirname(__file__), "reports")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
os.makedirs(app.config["REPORTS_FOLDER"], exist_ok=True)

parser  = PDFParser()
scorer  = RiskScorer()


# ── Routes ─────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/analyze", methods=["POST"])
def analyze():
    """
    POST /analyze
    Form fields:
      - file          : PDF file (required)
      - requested_limit: float, ₹ Crore (optional, default 10)
      - company_name  : override company name (optional)
      - qualitative_notes: free text from credit officer (optional)
    Returns: JSON with full analysis
    """
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400

    f = request.files["file"]
    if not f.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Only PDF files are supported"}), 400

    requested_limit = float(request.form.get("requested_limit", 10.0))
    company_name    = request.form.get("company_name", "").strip()
    notes           = request.form.get("qualitative_notes", "").strip()

    # Save upload
    file_id  = str(uuid.uuid4())[:8]
    pdf_path = os.path.join(app.config["UPLOAD_FOLDER"], f"{file_id}.pdf")
    f.save(pdf_path)

    try:
        # Parse PDF
        financial_data = parser.parse(pdf_path)
        if company_name:
            financial_data.company_name = company_name

        # Score risk
        decision = scorer.score(financial_data, requested_limit, notes)

        # Generate CAM report
        cam_filename = f"CAM_{file_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
        cam_path = os.path.join(app.config["REPORTS_FOLDER"], cam_filename)
        generate_cam(financial_data, decision, cam_path, notes, company_name, requested_limit)

        # Build response
        result = {
            "status": "success",
            "file_id": file_id,
            "cam_filename": cam_filename,
            "company_name": financial_data.company_name,
            "pages_parsed": financial_data.pages_parsed,
            "extraction_confidence": financial_data.extraction_confidence,
            "financial_summary": summarise(financial_data),
            "scoring": {
                "overall_score": decision.overall_score,
                "risk_grade": decision.risk_grade,
                "decision": decision.decision,
                "recommended_limit_cr": decision.recommended_limit_cr,
                "interest_rate": decision.interest_rate,
                "risk_premium": decision.risk_premium,
                "five_cs": [
                    {
                        "name": c.name,
                        "score": c.score,
                        "weight_pct": int(c.weight * 100),
                        "weighted_score": c.weighted_score,
                        "factors": c.factors,
                        "deductions": c.deductions,
                    }
                    for c in decision.five_cs
                ],
                "key_strengths":     decision.key_strengths,
                "key_concerns":      decision.key_concerns,
                "rejection_reasons": decision.rejection_reasons,
                "explanation":       decision.explanation,
            },
            "risk_flags":    financial_data.risk_flags,
            "legal_mentions": financial_data.legal_mentions,
            "fraud_keywords": financial_data.fraud_keywords,
        }
        return jsonify(result)

    except Exception as e:
        return jsonify({"error": f"Analysis failed: {str(e)}"}), 500
    finally:
        # Clean up uploaded file
        if os.path.exists(pdf_path):
            os.remove(pdf_path)


@app.route("/download/<filename>")
def download_report(filename):
    """Download generated CAM Word document."""
    path = os.path.join(app.config["REPORTS_FOLDER"], filename)
    if not os.path.exists(path):
        return jsonify({"error": "Report not found"}), 404
    return send_file(path, as_attachment=True,
                     download_name=filename,
                     mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


if __name__ == "__main__":
    print("\n" + "="*60)
    print("  INTELLI-CREDIT — AI Credit Risk Analyzer")
    print("  Running at: http://localhost:5000")
    print("="*60 + "\n")
    app.run(debug=True, port=5000)
