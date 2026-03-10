"""
Intelli-Credit: ML Risk Scoring Engine
Scores the Five Cs of Credit with explainable logic.
"""

from dataclasses import dataclass
from typing import List, Tuple
from core.pdf_parser import FinancialData


@dataclass
class ScoreBreakdown:
    name: str
    score: float          # 0–100
    weight: float         # 0–1
    weighted_score: float
    factors: List[str]    # Positive factors
    deductions: List[str] # Negative factors / deductions


@dataclass
class CreditDecision:
    overall_score: float              # 0–100
    risk_grade: str                   # AAA, AA, A, BBB, BB, B, CCC, D
    decision: str                     # "Approved" / "Approved with Caution" / "Rejected"
    recommended_limit_cr: float       # ₹ Crore
    interest_rate: float              # % p.a.
    risk_premium: float               # Over base rate
    five_cs: List[ScoreBreakdown]
    key_strengths: List[str]
    key_concerns: List[str]
    rejection_reasons: List[str]
    explanation: str


BASE_RATE = 9.0  # RBI repo-linked base rate %


class RiskScorer:
    """
    Scores the Five Cs of Credit:
      - Character  (25%) — integrity, legal history, governance
      - Capacity   (30%) — cash flow, debt service ability
      - Capital    (20%) — net worth, leverage
      - Collateral (15%) — asset backing
      - Conditions (10%) — sector, macro environment
    """

    WEIGHTS = {
        "Character":  0.25,
        "Capacity":   0.30,
        "Capital":    0.20,
        "Collateral": 0.15,
        "Conditions": 0.10,
    }

    def score(self, data: FinancialData,
              requested_limit_cr: float = 10.0,
              qualitative_notes: str = "") -> CreditDecision:
        """Run full scoring pipeline and return CreditDecision."""

        five_cs = [
            self._score_character(data, qualitative_notes),
            self._score_capacity(data, qualitative_notes),
            self._score_capital(data),
            self._score_collateral(data, requested_limit_cr),
            self._score_conditions(data, qualitative_notes),
        ]

        # Weighted overall score
        overall = sum(c.weighted_score for c in five_cs)
        overall = round(min(100, max(0, overall)), 1)

        grade = self._grade(overall)
        decision, reasons = self._decision(overall, data, five_cs)
        limit = self._recommended_limit(overall, requested_limit_cr, data, decision)
        rate, premium = self._interest_rate(overall)

        strengths, concerns = self._narrative(five_cs, data)
        explanation = self._explain(overall, grade, five_cs, decision, data, qualitative_notes)

        return CreditDecision(
            overall_score=overall,
            risk_grade=grade,
            decision=decision,
            recommended_limit_cr=limit,
            interest_rate=rate,
            risk_premium=premium,
            five_cs=five_cs,
            key_strengths=strengths,
            key_concerns=concerns,
            rejection_reasons=reasons,
            explanation=explanation,
        )

    # ─── Five Cs ──────────────────────────────────────────────────────────────

    def _score_character(self, data: FinancialData, notes: str) -> ScoreBreakdown:
        score = 80.0
        factors, deductions = [], []

        # Legal/fraud flags
        if data.legal_mentions == 0:
            factors.append("No legal proceedings detected in document")
        elif data.legal_mentions <= 2:
            score -= 10
            deductions.append(f"Minor legal mentions detected ({data.legal_mentions})")
        else:
            score -= 25
            deductions.append(f"Multiple legal mentions detected ({data.legal_mentions}) — elevated litigation risk")

        if data.fraud_keywords > 0:
            score -= 30
            deductions.append(f"Fraud-related keywords found ({data.fraud_keywords} mentions) — critical risk")

        # Risk flags from document
        severe_flags = [f for f in data.risk_flags if any(k in f.lower() for k in
                        ["going concern", "wilful defaulter", "nclt", "fraud", "npa"])]
        if severe_flags:
            score -= 25
            deductions.append(f"Severe risk flags: {', '.join(severe_flags)}")
        elif data.risk_flags:
            score -= 10
            factors.append(f"Minor risk flags present: {', '.join(data.risk_flags[:3])}")

        # Qualitative notes
        notes_lower = notes.lower()
        if any(k in notes_lower for k in ["good management", "experienced", "transparent", "cooperative"]):
            score += 5
            factors.append("Positive management assessment from due diligence")
        if any(k in notes_lower for k in ["evasive", "uncooperative", "refused", "non-responsive"]):
            score -= 20
            deductions.append("Management evasive or uncooperative during due diligence")

        score = round(min(100, max(0, score)), 1)
        w = self.WEIGHTS["Character"]
        return ScoreBreakdown("Character", score, w, round(score * w, 2), factors, deductions)

    def _score_capacity(self, data: FinancialData, notes: str) -> ScoreBreakdown:
        score = 60.0
        factors, deductions = [], []

        # Interest Coverage
        if data.interest_coverage:
            if data.interest_coverage >= 3.0:
                score += 15
                factors.append(f"Strong interest coverage ratio: {data.interest_coverage}x (≥3x threshold)")
            elif data.interest_coverage >= 1.5:
                score += 5
                factors.append(f"Adequate interest coverage: {data.interest_coverage}x")
            else:
                score -= 20
                deductions.append(f"Weak interest coverage: {data.interest_coverage}x (<1.5x — debt servicing stress)")

        # Net Profit Margin
        if data.net_profit_margin is not None:
            if data.net_profit_margin >= 10:
                score += 10
                factors.append(f"Healthy net profit margin: {data.net_profit_margin}%")
            elif data.net_profit_margin >= 5:
                score += 3
                factors.append(f"Moderate profit margin: {data.net_profit_margin}%")
            elif data.net_profit_margin < 0:
                score -= 25
                deductions.append(f"Negative profit margin: {data.net_profit_margin}% — company is loss-making")
            else:
                score -= 8
                deductions.append(f"Thin profit margin: {data.net_profit_margin}%")

        # DSCR
        if data.debt_service_coverage:
            if data.debt_service_coverage >= 1.5:
                score += 10
                factors.append(f"DSCR of {data.debt_service_coverage}x — adequate debt service capacity")
            elif data.debt_service_coverage >= 1.0:
                factors.append(f"DSCR of {data.debt_service_coverage}x — borderline")
            else:
                score -= 15
                deductions.append(f"DSCR {data.debt_service_coverage}x — insufficient cash flow to service debt")

        # Operating Cash Flow
        if data.operating_cash_flow:
            if data.operating_cash_flow > 0:
                factors.append(f"Positive operating cash flow: ₹{data.operating_cash_flow:.1f} Cr")
            else:
                score -= 10
                deductions.append("Negative operating cash flow — cash burn risk")

        # Qualitative capacity notes
        notes_lower = notes.lower()
        if any(k in notes_lower for k in ["40% capacity", "low capacity", "underutilized"]):
            score -= 15
            deductions.append("Factory/plant operating at significantly below capacity (site visit observation)")
        elif any(k in notes_lower for k in ["full capacity", "high utilization", "80%", "90%"]):
            score += 5
            factors.append("High capacity utilization observed during site visit")

        score = round(min(100, max(0, score)), 1)
        w = self.WEIGHTS["Capacity"]
        return ScoreBreakdown("Capacity", score, w, round(score * w, 2), factors, deductions)

    def _score_capital(self, data: FinancialData) -> ScoreBreakdown:
        score = 65.0
        factors, deductions = [], []

        # Debt to Equity
        if data.debt_to_equity is not None:
            if data.debt_to_equity <= 1.0:
                score += 15
                factors.append(f"Low leverage: D/E ratio of {data.debt_to_equity}x (≤1x)")
            elif data.debt_to_equity <= 2.0:
                score += 5
                factors.append(f"Moderate leverage: D/E ratio of {data.debt_to_equity}x")
            elif data.debt_to_equity <= 3.5:
                score -= 10
                deductions.append(f"High leverage: D/E ratio of {data.debt_to_equity}x (>2x threshold)")
            else:
                score -= 25
                deductions.append(f"Very high leverage: D/E ratio of {data.debt_to_equity}x — over-leveraged")

        # Net Worth / Equity
        if data.total_equity:
            if data.total_equity >= 50:
                score += 10
                factors.append(f"Strong net worth: ₹{data.total_equity:.1f} Cr")
            elif data.total_equity >= 10:
                factors.append(f"Moderate net worth: ₹{data.total_equity:.1f} Cr")
            elif data.total_equity < 0:
                score -= 30
                deductions.append("Negative net worth — technically insolvent")

        # Return on Assets
        if data.return_on_assets is not None:
            if data.return_on_assets >= 8:
                score += 8
                factors.append(f"Good return on assets: {data.return_on_assets}%")
            elif data.return_on_assets < 0:
                score -= 10
                deductions.append(f"Negative ROA: {data.return_on_assets}%")

        score = round(min(100, max(0, score)), 1)
        w = self.WEIGHTS["Capital"]
        return ScoreBreakdown("Capital", score, w, round(score * w, 2), factors, deductions)

    def _score_collateral(self, data: FinancialData, requested_limit: float) -> ScoreBreakdown:
        score = 60.0
        factors, deductions = [], []

        # Asset coverage
        if data.total_assets and requested_limit > 0:
            coverage = data.total_assets / requested_limit
            if coverage >= 2.0:
                score += 20
                factors.append(f"Strong asset coverage: {coverage:.1f}x of requested limit")
            elif coverage >= 1.2:
                score += 8
                factors.append(f"Adequate asset coverage: {coverage:.1f}x of requested limit")
            else:
                score -= 15
                deductions.append(f"Thin asset coverage: {coverage:.1f}x of requested limit (<1.2x)")

        # Current ratio (liquidity as proxy for collateral quality)
        if data.current_ratio:
            if data.current_ratio >= 2.0:
                score += 10
                factors.append(f"Healthy current ratio: {data.current_ratio}x")
            elif data.current_ratio >= 1.2:
                score += 3
                factors.append(f"Adequate current ratio: {data.current_ratio}x")
            else:
                score -= 12
                deductions.append(f"Poor current ratio: {data.current_ratio}x (<1.2x — liquidity stress)")

        if not data.total_assets:
            deductions.append("Asset details not available in document — collateral assessment limited")
            score -= 10

        score = round(min(100, max(0, score)), 1)
        w = self.WEIGHTS["Collateral"]
        return ScoreBreakdown("Collateral", score, w, round(score * w, 2), factors, deductions)

    def _score_conditions(self, data: FinancialData, notes: str) -> ScoreBreakdown:
        score = 65.0
        factors, deductions = [], []
        notes_lower = notes.lower()

        # Sector conditions from qualitative notes
        if any(k in notes_lower for k in ["headwinds", "downturn", "slowdown", "rbi regulation", "ban", "shutdown"]):
            score -= 15
            deductions.append("Adverse sector/macro conditions noted")
        elif any(k in notes_lower for k in ["tailwinds", "growing sector", "government support", "pli scheme"]):
            score += 10
            factors.append("Favorable sector conditions noted")

        # Revenue trend as a proxy
        if data.revenue and data.revenue > 0:
            factors.append(f"Active revenue-generating business (₹{data.revenue:.1f} Cr)")
        else:
            score -= 5
            deductions.append("Revenue not confirmed from document")

        # High negative sentiment = challenging conditions
        if data.negative_sentiment_count > 15:
            score -= 12
            deductions.append(f"High negative sentiment in document ({data.negative_sentiment_count} instances) — challenging environment")
        elif data.negative_sentiment_count > 8:
            score -= 5
            deductions.append("Moderate negative sentiment in document")
        else:
            factors.append("Relatively positive document tone")

        score = round(min(100, max(0, score)), 1)
        w = self.WEIGHTS["Conditions"]
        return ScoreBreakdown("Conditions", score, w, round(score * w, 2), factors, deductions)

    # ─── Decision helpers ─────────────────────────────────────────────────────

    def _grade(self, score: float) -> str:
        if score >= 88: return "AAA"
        if score >= 80: return "AA"
        if score >= 72: return "A"
        if score >= 64: return "BBB"
        if score >= 56: return "BB"
        if score >= 48: return "B"
        if score >= 40: return "CCC"
        return "D"

    def _decision(self, score: float, data: FinancialData, five_cs) -> Tuple[str, List[str]]:
        reasons = []

        # Hard rejections
        if data.fraud_keywords > 2:
            reasons.append("Multiple fraud-related keywords in document — critical risk flag")
        if data.debt_to_equity and data.debt_to_equity > 4:
            reasons.append(f"Extremely high leverage (D/E: {data.debt_to_equity}x) — debt unsustainable")
        cap_c = next(c for c in five_cs if c.name == "Capacity")
        if cap_c.score < 35:
            reasons.append("Critically weak debt service capacity — insufficient cash flows to service new debt")
        char_c = next(c for c in five_cs if c.name == "Character")
        if char_c.score < 35:
            reasons.append("Serious character / integrity concerns detected")

        if reasons or score < 40:
            if not reasons:
                reasons.append(f"Overall risk score ({score}) below minimum threshold of 40")
            return "Rejected", reasons

        if score >= 64:
            return "Approved", []
        return "Approved with Caution", []

    def _recommended_limit(self, score: float, requested: float,
                           data: FinancialData, decision: str) -> float:
        if decision == "Rejected":
            return 0.0
        # Scale limit based on score
        if score >= 80:
            factor = 1.0
        elif score >= 64:
            factor = 0.80
        elif score >= 56:
            factor = 0.60
        else:
            factor = 0.40

        limit = requested * factor

        # Cap at 3x equity if equity available
        if data.total_equity and data.total_equity > 0:
            max_limit = data.total_equity * 3
            limit = min(limit, max_limit)

        return round(limit, 2)

    def _interest_rate(self, score: float) -> Tuple[float, float]:
        if score >= 80: premium = 0.50
        elif score >= 72: premium = 1.00
        elif score >= 64: premium = 1.50
        elif score >= 56: premium = 2.25
        elif score >= 48: premium = 3.00
        else: premium = 4.00
        return round(BASE_RATE + premium, 2), premium

    def _narrative(self, five_cs, data: FinancialData):
        strengths, concerns = [], []
        for c in five_cs:
            if c.score >= 70:
                if c.factors:
                    strengths.append(f"[{c.name}] {c.factors[0]}")
            if c.score < 55:
                if c.deductions:
                    concerns.append(f"[{c.name}] {c.deductions[0]}")
        if data.risk_flags:
            concerns.append(f"Risk flags in document: {', '.join(data.risk_flags[:4])}")
        return strengths[:5], concerns[:5]

    def _explain(self, score, grade, five_cs, decision, data, notes) -> str:
        lines = [
            f"Intelli-Credit scored this application at {score}/100 (Grade: {grade}).",
            f"Decision: {decision}.",
            "",
            "Scoring breakdown across Five Cs of Credit:",
        ]
        for c in five_cs:
            lines.append(f"  • {c.name} ({int(c.weight*100)}%): {c.score}/100 → Weighted {c.weighted_score:.1f} pts")
            for f in c.factors[:2]:
                lines.append(f"      ✓ {f}")
            for d in c.deductions[:2]:
                lines.append(f"      ✗ {d}")

        if notes.strip():
            lines += ["", f"Qualitative inputs considered: {notes[:200]}"]

        if data.risk_flags:
            lines += ["", f"Document risk flags: {', '.join(data.risk_flags)}"]

        lines += [
            "",
            "This assessment is generated by Intelli-Credit AI. All decisions must be",
            "reviewed by a qualified credit officer before final sanction."
        ]
        return "\n".join(lines)
