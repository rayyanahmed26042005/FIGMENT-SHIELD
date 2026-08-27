"""
FIGMENT Biometric Agent — Service Implementation.
Evaluates keystroke dynamics and touch characteristics using trained Random Forest classifier.
Falls back to simulation heuristics if model is not yet loaded.
"""

import time
import random
from typing import Dict, Any, List
import numpy as np

from app.agents.biometric.interface import BiometricAgentInterface
from app.models.model_registry import registry
from app.schemas.fraud import AgentResult
from training.train_biometric import BIOMETRIC_FEATURES
from app.utils.logger import get_logger

logger = get_logger(__name__)


class BiometricAgent(BiometricAgentInterface):
    """
    Biometric Agent — Detects imposters via keystroke & touch dynamics.
    Uses trained Random Forest classifier and StandardScaler.
    """

    def __init__(self):
        self._name = "Biometric"
        logger.info("BiometricAgent initialized with ModelRegistry integration")

    async def predict(self, features: Dict[str, Any]) -> AgentResult:
        start = time.perf_counter()
        model, scaler = registry.get_biometric_model()

        # If trained ML model is available, use it
        if model is not None and scaler is not None:
            # Map input features to BIOMETRIC_FEATURES
            vals = [
                float(features.get("typing_speed", features.get("typing_speed_ms", 180.0))),
                float(features.get("hold_time", features.get("hold_time_ms", 85.0))),
                float(features.get("flight_time", features.get("flight_time_ms", 45.0))),
                float(features.get("touch_pressure", 0.55)),
                float(features.get("touch_size", 0.65)),
            ]
            X = np.array([vals])
            X_scaled = scaler.transform(X)

            # Target: 1 = IMPOSTER, 0 = GENUINE
            prob_imposter = float(model.predict_proba(X_scaled)[0, 1])
            score = round(prob_imposter * 100.0, 2)

            reasons: List[str] = []
            if score >= 60:
                reasons.append(f"Biometric ML Model detected typing anomaly (Imposter Probability {score:.1f}%)")
            elif score >= 35:
                reasons.append(f"Moderate variance in keystroke/touch dynamics ({score:.1f}% risk)")
            else:
                reasons.append("Biometric dynamics match legitimate user typing profile")

            elapsed = (time.perf_counter() - start) * 1000

            return AgentResult(
                agent_name=self._name,
                risk_score=score,
                reason=reasons[0],
                details={
                    "model_used": "StandardScaler + Random Forest",
                    "imposter_probability": round(prob_imposter, 4),
                    "features_analyzed": dict(zip(BIOMETRIC_FEATURES, vals)),
                    "all_reasons": reasons,
                },
                latency_ms=round(elapsed, 2),
            )

        # ── Fallback Simulation if model not loaded ────────────
        mismatch_roll = random.random()
        reasons = []
        if mismatch_roll < 0.05:
            score = random.uniform(40, 70)
            reasons.append("Significant typing pattern mismatch detected")
        elif mismatch_roll < 0.15:
            score = random.uniform(15, 40)
            reasons.append("Moderate typing speed deviation from user baseline")
        else:
            score = random.uniform(0, 15)
            reasons.append("Biometric patterns match user baseline")

        score = min(100.0, max(0.0, score))
        elapsed = (time.perf_counter() - start) * 1000

        return AgentResult(
            agent_name=self._name,
            risk_score=round(score, 2),
            reason=reasons[0],
            details={
                "model_used": "Simulation Fallback",
                "all_reasons": reasons,
            },
            latency_ms=round(elapsed, 2),
        )
