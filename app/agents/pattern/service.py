"""
FIGMENT Pattern Agent — Service Implementation.
Evaluates transaction message text using trained TF-IDF + Logistic Regression model.
Falls back to heuristic rules if model is not yet loaded.
"""

import time
from typing import Dict, Any, List
import numpy as np

from app.agents.pattern.interface import PatternAgentInterface
from app.models.model_registry import registry
from app.schemas.fraud import AgentResult
from training.utils import clean_text_for_pattern
from app.utils.logger import get_logger

logger = get_logger(__name__)


class PatternAgent(PatternAgentInterface):
    """
    Pattern Agent — Detects scam, phishing, and extortion messages.
    Uses trained TF-IDF vectorizer and Logistic Regression classifier.
    """

    def __init__(self):
        self._name = "Pattern"
        logger.info("PatternAgent initialized with ModelRegistry integration")

    @staticmethod
    def _evidence_score(features: Dict[str, Any]) -> float:
        """Return risk only for observable scam evidence, never a blank note.

        The prior text classifier had a sizeable intercept, so an empty note
        inherited a ~38% fraud score and routine notes such as “milk payment”
        could be flagged.  For this demo it is a verifier of explicit scam
        signals (links, urgency/threat language, and social-engineering
        identifiers), not a guesser about ordinary payment notes.
        """
        if not str(features.get("message_text") or "").strip():
            return 0.0

        urgency = int(features.get("urgency_keyword_count", 0) or 0)
        threats = int(features.get("threat_keyword_count", 0) or 0)
        has_url = bool(features.get("contains_url", False))
        has_phone = bool(features.get("contains_phone", False))
        has_upi = bool(features.get("contains_upi_id", False))
        bank_context = int(features.get("bank_keyword_count", 0) or 0) > 0

        # A standalone keyword such as “refund”, “update”, or “verification”
        # is common in legitimate notes. Require a link/threat or corroborated
        # urgency before treating the text as social engineering.
        corroborated_urgency = urgency >= 2 or (urgency > 0 and (bank_context or has_phone))
        if not (has_url or threats or corroborated_urgency):
            return 0.0

        score = 0.0
        if has_url:
            score += 42.0
        score += min(30.0, urgency * 12.0)
        score += min(30.0, threats * 15.0)
        if has_phone and bank_context:
            score += 12.0
        if has_upi and (has_url or urgency or threats):
            score += 8.0
        if features.get("has_all_caps_words", False) and (has_url or urgency or threats):
            score += 5.0
        return min(100.0, score)

    async def predict(self, features: Dict[str, Any]) -> AgentResult:
        start = time.perf_counter()
        message = features.get("message_text", "")
        model, vectorizer = registry.get_pattern_model()
        evidence_score = self._evidence_score(features)

        # Explicitly neutralize absent and routine payment notes before the ML
        # model sees them. This is the important guard against classifier
        # hallucinations in ordinary UPI transactions.
        if evidence_score == 0.0:
            elapsed = (time.perf_counter() - start) * 1000
            return AgentResult(
                agent_name=self._name,
                risk_score=0.0,
                reason="No suspicious message or link was provided",
                details={
                    "model_used": "Evidence-gated pattern analysis",
                    "probability": 0.0,
                    "keywords_found": [],
                    "all_reasons": ["No suspicious message or link was provided"],
                    "language": features.get("language", "ENGLISH"),
                },
                latency_ms=round(elapsed, 2),
            )

        # If trained ML model is available, use it
        if model is not None and vectorizer is not None:
            cleaned = clean_text_for_pattern(message)
            X_vec = vectorizer.transform([cleaned])
            prob_fraud = float(model.predict_proba(X_vec)[0, 1])
            # The learned probability refines explicit evidence; it cannot add
            # risk when evidence is absent (handled above).
            score = round(max(evidence_score, prob_fraud * 100.0), 2)

            reasons: List[str] = []
            keywords_found = features.get("urgency_keywords_found", []) + features.get("bank_keywords_found", [])

            if score >= 70:
                reasons.append(f"ML Classifier detected high-probability scam message ({score:.1f}% confidence)")
            elif score >= 35:
                reasons.append(f"ML Classifier flagged suspicious message patterns ({score:.1f}% risk)")
            else:
                reasons.append("ML Classifier verified message as normal/legitimate")

            # Enrich with detected pattern signals for explainability
            if features.get("contains_url", False):
                reasons.append("Message contains URL (potential phishing link)")
            if features.get("contains_upi_id", False):
                reasons.append("Message contains UPI VPA (potential social engineering)")
            if features.get("urgency_keyword_count", 0) > 0:
                reasons.append(f"Contains urgency/scam keyword(s): {', '.join(features.get('urgency_keywords_found', [])[:3])}")
            if features.get("has_all_caps_words", False):
                reasons.append("Message contains ALL CAPS words (urgency indicator)")

            elapsed = (time.perf_counter() - start) * 1000

            return AgentResult(
                agent_name=self._name,
                risk_score=score,
                reason=reasons[0],
                details={
                    "model_used": "TF-IDF + Logistic Regression",
                    "probability": round(prob_fraud, 4),
                    "keywords_found": keywords_found,
                    "all_reasons": reasons,
                    "language": features.get("language", "ENGLISH"),
                },
                latency_ms=round(elapsed, 2),
            )

        # ── Fallback Rule-Based Scoring if model not loaded ─────
        score = evidence_score
        reasons = []
        keywords_found = []

        urgency_count = features.get("urgency_keyword_count", 0)
        urgency_words = features.get("urgency_keywords_found", [])
        if urgency_count > 0:
            keywords_found.extend(urgency_words)
            reasons.append(f"Contains {urgency_count} urgency/scam keyword(s): {', '.join(urgency_words[:3])}")

        if features.get("contains_url", False):
            reasons.append("Message contains URL (potential phishing link)")

        if features.get("contains_upi_id", False):
            reasons.append("Message contains UPI VPA (potential social engineering)")

        if features.get("contains_phone", False):
            reasons.append("Message contains phone number")

        bank_count = features.get("bank_keyword_count", 0)
        bank_words = features.get("bank_keywords_found", [])
        if bank_count > 0:
            keywords_found.extend(bank_words)
            reasons.append(f"References bank(s): {', '.join(bank_words[:3])}")

        score = min(100.0, score)
        if not reasons:
            reasons.append("Clean message, no scam patterns detected")

        elapsed = (time.perf_counter() - start) * 1000

        return AgentResult(
            agent_name=self._name,
            risk_score=round(score, 2),
            reason=reasons[0],
            details={
                "model_used": "Rule-based Fallback",
                "keywords_found": keywords_found,
                "all_reasons": reasons,
                "language": features.get("language", "ENGLISH"),
            },
            latency_ms=round(elapsed, 2),
        )
