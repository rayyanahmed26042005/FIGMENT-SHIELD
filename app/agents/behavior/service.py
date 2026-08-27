"""
FIGMENT Behavior Agent — Service Implementation.
Evaluates user transaction behavior using trained Isolation Forest anomaly detection.
Falls back to heuristic rules if model is not yet loaded.
"""

import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.agents.behavior.interface import BehaviorAgentInterface
from app.agents.behavior.fast_inference import BehaviorInferenceEngine
from app.models.model_registry import registry
from app.schemas.fraud import AgentResult
from app.utils.logger import get_logger

logger = get_logger(__name__)

# The current personal-behaviour contract. The persisted manifest is
# authoritative; this fallback is kept in sync with the training pipeline.
V1_3_NUMERICAL_FEATURES = [
    "amount", "average_amount_30d", "amount_ratio",
    "confirmation_dwell_time_ms", "amount_entry_duration_ms",
    "largest_pause_during_amount_entry_ms", "amount_edit_count",
    "recipient_change_count", "back_navigation_count", "retry_attempt_count",
]
V1_3_CATEGORICAL_FEATURES = ["payment_mode"]

# v1.2 compatibility contract for an older artifact.
V1_2_NUMERICAL_FEATURES = [
    "amount", "average_amount_30d", "amount_ratio", "merchant_seen_before",
    "receiver_seen_before", "transaction_count_1h", "transaction_count_24h",
    "hour_of_day", "new_device", "location_changed", "confirmation_dwell_time_ms",
    "amount_entry_duration_ms", "largest_pause_during_amount_entry_ms",
    "amount_edit_count", "recipient_change_count", "back_navigation_count",
    "retry_attempt_count", "warning_dismissed", "recipient_verified_before_payment",
]
V1_2_CATEGORICAL_FEATURES = ["network_type", "payment_mode"]

# Compatibility contract for a v1.1 artifact while v1.2 has not yet been trained.
# Deprecated fields receive neutral defaults and are never accepted from the API.
LEGACY_V1_1_NUMERICAL_FEATURES = [
    "amount", "hour_of_day", "merchant_seen_before", "receiver_seen_before",
    "transaction_count_1h", "transaction_count_24h", "average_amount_30d",
    "amount_ratio", "new_device", "location_changed", "confirmation_dwell_time_ms",
    "amount_edit_count", "recipient_change_count", "back_navigation_count",
    "retry_attempt_count", "warning_dismissed", "upi_id_paste_count",
    "confirmation_screen_views", "time_from_recipient_to_pay_ms", "scroll_before_confirm",
    "hesitation_score", "interaction_anomaly_score", "navigation_uncertainty",
    "edit_ratio", "recipient_uncertainty",
]
LEGACY_V1_1_CATEGORICAL_FEATURES = ["network_type", "merchant_category", "payment_mode"]


class BehaviorAgent(BehaviorAgentInterface):
    """
    Behavior Agent — Detects spending anomalies and behavioral shifts.
    Uses trained Isolation Forest model, scaler, and one-hot encoder.
    """

    def __init__(self):
        self._name = "Behavior"
        self._engine: Optional[BehaviorInferenceEngine] = None
        self._engine_lock = threading.Lock()
        logger.info("BehaviorAgent initialized with ModelRegistry integration")

    @staticmethod
    def _calibrated_risk(decision_score: float) -> float:
        """Map the actual Isolation Forest decision score to a smooth risk %.

        Isolation Forest has no ``predict_proba``. Its decision function is
        therefore calibrated against percentiles measured on the normal rows
        used to train *this* model. This is a model-derived conversion, not a
        feature rule or a fixed behaviour score.
        """
        manifest = registry.get_behavior_feature_contract() or {}
        calibration = manifest.get("risk_calibration") or {}
        try:
            p01 = float(calibration["normal_score_p01"])
            p05 = float(calibration["normal_score_p05"])
            p50 = float(calibration["normal_score_p50"])
            p95 = float(calibration["normal_score_p95"])
            p99 = float(calibration["normal_score_p99"])
        except (KeyError, TypeError, ValueError):
            logger.error("Behavior model is missing decision-score calibration metadata")
            return 50.0

        lower = p01 - max(0.01, abs(p01) * 0.5)
        risk = np.interp(
            decision_score,
            [lower, 0.0, p05, p50, p95, p99],
            [99.0, 55.0, 25.0, 10.0, 3.0, 1.0],
        )
        return round(float(np.clip(risk, 1.0, 99.0)), 2)

    # ── Inference engine lifecycle ─────────────────────────────
    def _get_engine(self, model, scaler, encoder) -> BehaviorInferenceEngine:
        """Return the fast-inference engine, rebuilding it after a hot reload.

        Table precomputation is done once per artifact generation rather than
        per request; ``registry.generation`` changes only when models are
        (re)loaded from disk.
        """
        generation = registry.generation
        engine = self._engine
        if engine is not None and engine.generation == generation:
            return engine

        with self._engine_lock:
            engine = self._engine
            if engine is None or engine.generation != generation:
                engine = BehaviorInferenceEngine(model, scaler, encoder, generation)
                self._engine = engine
            return engine

    def warmup(self) -> bool:
        """Build the inference tables ahead of the first request.

        Called during application startup so the first real transaction does
        not pay the one-off table-precomputation cost.
        """
        model, scaler, encoder = registry.get_behavior_model()
        if model is None or scaler is None or encoder is None:
            return False
        engine = self._get_engine(model, scaler, encoder)
        numerical, categorical = self._feature_contract(
            registry.get_behavior_model_version(), scaler, encoder
        )
        try:
            engine.decision_score(
                [0.0] * len(numerical), ["UNKNOWN"] * len(categorical), categorical
            )
        except Exception as exc:
            logger.warning("Behavior warmup inference failed: %s", exc)
            return False
        return engine.fully_optimized

    @staticmethod
    def _feature_contract(model_version: str, scaler, encoder) -> Tuple[List[str], List[str]]:
        """Resolve the numeric and categorical column order for the loaded artifact."""
        if model_version in {"1.2.0", "1.3.0"}:
            contract = registry.get_behavior_feature_contract()
            if contract:
                return list(contract["numerical_features"]), list(contract["categorical_features"])
            if model_version == "1.3.0":
                return list(V1_3_NUMERICAL_FEATURES), list(V1_3_CATEGORICAL_FEATURES)
            return list(V1_2_NUMERICAL_FEATURES), list(V1_2_CATEGORICAL_FEATURES)

        # Earlier artifacts did not persist a feature manifest. Infer the
        # numeric prefix from the fitted scaler, while retaining the original
        # transaction-feature ordering used before v1.2.
        encoded_width = len(encoder.get_feature_names_out())
        numeric_width = int(scaler.n_features_in_ - encoded_width)
        return (
            list(LEGACY_V1_1_NUMERICAL_FEATURES[:numeric_width]),
            list(LEGACY_V1_1_CATEGORICAL_FEATURES),
        )

    @staticmethod
    def _validate_feature_ranges(features: Dict[str, Any]) -> Dict[str, Any]:
        """Clamp interaction telemetry to the trained model's supported ranges.

        This protects direct/internal callers as well as API clients already
        normalized by Pydantic. A warning retains an audit trail of bad input.
        """
        limits = {
            "confirmation_dwell_time_ms": (0.0, 120_000.0, float),
            "amount_entry_duration_ms": (0.0, 60_000.0, float),
            "largest_pause_during_amount_entry_ms": (0.0, 30_000.0, float),
            "amount_edit_count": (0, 10, int),
            "recipient_change_count": (0, 5, int),
            "back_navigation_count": (0, 5, int),
            "retry_attempt_count": (0, 5, int),
        }
        normalized = dict(features)
        for name, (minimum, maximum, value_type) in limits.items():
            raw = features.get(name, minimum)
            invalid = False
            try:
                value = value_type(float(raw))
            except (TypeError, ValueError):
                value = minimum
                invalid = True
            clamped = min(maximum, max(minimum, value))
            if invalid or value != clamped:
                logger.warning(
                    "Clamped invalid behavior interaction feature %s from %r to %r",
                    name, raw, clamped,
                )
            normalized[name] = clamped
        return normalized

    async def predict(self, features: Dict[str, Any]) -> AgentResult:
        start = time.perf_counter()
        features = self._validate_feature_ranges(features)
        model, scaler, encoder = registry.get_behavior_model()
        model_version = registry.get_behavior_model_version()

        # If trained ML model is available, use it
        if model is not None and scaler is not None and encoder is not None:
            numerical_features, categorical_features = self._feature_contract(
                model_version, scaler, encoder
            )
            num_vals = [float(features.get(k, 0)) for k in numerical_features]
            cat_vals = [
                str(features.get(name, "UNKNOWN" if name != "payment_mode" else "UPI_INTENT")).upper()
                for name in categorical_features
            ]

            # Isolation Forest decision score: negative = outlier, positive = inlier.
            # Range is roughly -0.3 to +0.3. The engine reproduces
            # decision_function() from precomputed tables — see fast_inference.
            engine = self._get_engine(model, scaler, encoder)
            dec_score = engine.decision_score(num_vals, cat_vals, categorical_features)

            # IsolationForest.predict classifies points with decision_function < 0
            # as outliers; avoid a second identical forest traversal.
            is_outlier = int(dec_score < 0.0)

            score = self._calibrated_risk(dec_score)
            if is_outlier:
                reasons = ["Isolation Forest detected behaviour outside the trained baseline"]
            elif score >= 25:
                reasons = ["Behaviour is close to the edge of the trained baseline"]
            else:
                reasons = ["Behaviour is consistent with the trained baseline"]

            elapsed = (time.perf_counter() - start) * 1000

            return AgentResult(
                agent_name=self._name,
                risk_score=score,
                reason=reasons[0],
                details={
                    "model_used": f"Isolation Forest v{model_version}",
                    "decision_score": round(dec_score, 4),
                    "is_outlier": bool(is_outlier),
                    "calibrated_risk": score,
                    "all_reasons": reasons,
                },
                latency_ms=round(elapsed, 2),
            )

        # A missing model must not silently turn into a rules-based score.
        elapsed = (time.perf_counter() - start) * 1000
        return AgentResult(
            agent_name=self._name,
            risk_score=0.0,
            reason="Behavior model is unavailable",
            details={
                "model_used": "Unavailable",
                "all_reasons": [],
            },
            latency_ms=round(elapsed, 2),
        )
