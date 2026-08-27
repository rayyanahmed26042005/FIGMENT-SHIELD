"""
FIGMENT Fusion — Risk Engine.
Combines all agent scores using weighted fusion with rule-based bonuses.
Loads weights from weights.json with hot reload support.

Formula:
    Risk = w_p * P + w_b * B + w_n * N + w_t * T + RuleBonus
"""

import os
import json
from typing import Any, Dict, List, Optional, Tuple
from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEIGHTS_FILE = os.path.join(BASE_DIR, "weights.json")


class RiskFusionEngine:
    """
    Core risk fusion engine.
    Combines weighted agent scores with rule-based bonuses.
    Supports reading from and hot-reloading weights.json.
    """

    def __init__(self):
        self._weights = {
            "pattern": settings.weight_pattern,
            "behavior": settings.weight_behavior,
            "network": settings.weight_network,
            "biometric": settings.weight_biometric,
        }
        self._rule_bonuses = {
            "blacklisted_merchant": settings.rule_blacklisted_merchant,
            "new_device": settings.rule_new_device,
            "high_amount_ratio": settings.rule_high_amount_ratio,
            "late_night": settings.rule_late_night,
            "location_changed": settings.rule_location_changed,
            "long_confirmation_delay": settings.rule_long_confirmation_delay,
            "multiple_amount_edits": settings.rule_multiple_amount_edits,
            "warning_dismissed": settings.rule_warning_dismissed,
            "interaction_anomaly": settings.rule_interaction_anomaly,
            "repeated_back_navigation": settings.rule_repeated_back_navigation,
            "receiver_not_in_contacts": getattr(
                settings, "rule_receiver_not_in_contacts", 8.0
            ),
        }
        self.reload_weights()
        logger.info(f"RiskFusionEngine initialized with weights: {self._weights}")

    def reload_weights(self) -> Dict[str, float]:
        """Load or reload weights from weights.json."""
        if os.path.exists(WEIGHTS_FILE):
            try:
                with open(WEIGHTS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    agent_weights = data.get("agent_weights", data)
                    total = sum(agent_weights.values())
                    if abs(total - 1.0) <= 0.01:
                        self._weights = agent_weights
                        self._rule_bonuses.update(data.get("behavior_rule_bonuses", {}))
                        logger.info(f"Loaded weights from {WEIGHTS_FILE}: {self._weights}")
                    else:
                        logger.warning(f"Weights in {WEIGHTS_FILE} do not sum to 1.0 (got {total}). Keeping existing.")
            except Exception as e:
                logger.error(f"Failed to read {WEIGHTS_FILE}: {e}")
        return self._weights

    @property
    def weights(self) -> Dict[str, float]:
        return self._weights

    def calculate_risk(
        self,
        agent_scores: Dict[str, float],
        behavioral_features: Dict[str, Any],
        network_features: Dict[str, Any],
        contact_features: Optional[Dict[str, Any]] = None,
    ) -> Tuple[float, float, List[str], Dict[str, Any]]:
        """
        Calculate the final composite risk score.

        Returns:
            Tuple of (final_risk_score, rule_bonus, rules_triggered,
            weighted_contributions). The contributions dict shows how many
            points each agent actually put on the board, which is what makes a
            score auditable — a raw agent score of 80 means something very
            different at a 35% weight than at 10%.
        """
        # 1. Weighted combination
        contributions = {
            agent: round(self._weights.get(agent, 0.0) * score, 2)
            for agent, score in agent_scores.items()
        }
        weighted_score = sum(contributions.values())

        # 2. Rule-based bonuses
        rule_bonus, rules_triggered = self._evaluate_rules(
            behavioral_features, network_features, contact_features
        )

        # 3. Final score. Behaviour contributes only its Isolation Forest
        # output; no amount, dwell, edit, device, location, or contact rule is
        # allowed to manufacture extra risk.
        final_score = min(100.0, max(0.0, weighted_score + rule_bonus))

        weighted_contributions = {
            "agents": {
                agent: {
                    "raw_score": round(float(agent_scores.get(agent, 0.0)), 2),
                    "weight": self._weights.get(agent, 0.0),
                    "contribution": contributions.get(agent, 0.0),
                }
                for agent in agent_scores
            },
            "weighted_subtotal": round(weighted_score, 2),
            "rule_bonus": round(rule_bonus, 2),
            "final_risk_score": round(final_score, 2),
        }

        return round(final_score, 2), rule_bonus, rules_triggered, weighted_contributions

    def _evaluate_rules(
        self,
        behavioral_features: Dict[str, Any],
        network_features: Dict[str, Any],
        contact_features: Optional[Dict[str, Any]] = None,
    ) -> Tuple[float, List[str]]:
        """
        Known fraud-network membership is the sole deterministic safety rule.
        All behavioural and amount risk comes from Isolation Forest.
        """
        bonus = 0.0
        triggered = []

        if network_features.get("receiver_blacklisted", False):
            bonus += self._rule_bonuses["blacklisted_merchant"]
            triggered.append("BLACKLISTED_MERCHANT")

        return bonus, triggered

    @staticmethod
    def _receiver_missing_from_contacts(
        behavioral_features: Dict[str, Any],
        contact_features: Optional[Dict[str, Any]],
    ) -> bool:
        """Should the "not a saved contact" bonus fire?

        Gated deliberately narrowly, because the naive version of this rule is
        actively harmful:

        * Only for person-to-person transfers. Nobody has Swiggy in their
          address book, so an ungated rule would penalise every legitimate
          merchant payment.
        * Only when the contact status is actually known. ``None`` means we have
          no address-book signal at all, which is not evidence of anything.
        * Only when the user has a non-empty contact book. For a user we know
          nothing about, "not in contacts" is a statement about our data rather
          than about the payee.
        """
        if not contact_features:
            return False
        if contact_features.get("receiver_in_contacts") is not False:
            return False
        if int(contact_features.get("contact_book_size", 0)) <= 0:
            return False

        payment_mode = str(behavioral_features.get("payment_mode", "")).upper()
        category = str(behavioral_features.get("merchant_category", "")).upper()
        peer_to_peer = (
            "P2P" in payment_mode
            or payment_mode in {"UPI_COLLECT", "UPI_TRANSFER"}
            or category in {"PEER_TO_PEER", "P2P", "FRIEND", "PERSONAL", "UNKNOWN"}
        )
        return peer_to_peer

    def update_weights(self, new_weights: Dict[str, float]):
        """Update agent weights dynamically and save to weights.json."""
        total = sum(new_weights.values())
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Weights must sum to 1.0, got {total}")
        self._weights.update(new_weights)
        try:
            with open(WEIGHTS_FILE, "w", encoding="utf-8") as f:
                json.dump({"agent_weights": self._weights, "behavior_rule_bonuses": self._rule_bonuses}, f, indent=2)
        except Exception:
            pass
        logger.info(f"Agent weights updated: {self._weights}")
