"""
FIGMENT Network Agent — Service implementation.
Graph-based risk scoring using merchant/device/account relationships.
"""

import time
from typing import Dict, Any

from app.agents.network.interface import NetworkAgentInterface
from app.schemas.fraud import AgentResult
from app.utils.logger import get_logger

logger = get_logger(__name__)


class NetworkAgent(NetworkAgentInterface):
    """
    Network Agent — Assesses fraud risk using graph relationships.

    Scoring based on graph features:
    - Blacklisted merchant → +40
    - High merchant risk score → scaled contribution
    - Fraud cluster connections → +15 each
    - Shared devices (>1 user) → +10 per extra user
    - Shared blacklisted receivers → +12 each
    """

    def __init__(self):
        self._name = "Network"
        logger.info("NetworkAgent initialized")

    async def predict(self, features: Dict[str, Any]) -> AgentResult:
        """
        Analyze network/graph features and return graph-based risk score.

        Args:
            features: Network features dict from graph DB lookup.

        Returns:
            AgentResult with risk_score (0-100), reason, and graph details.
        """
        start = time.perf_counter()

        score = 0.0
        reasons = []

        # Blacklisted merchant (strongest signal)
        if features.get("receiver_blacklisted", False):
            score += 40
            reasons.append("Receiver belongs to blacklisted merchant cluster")

        if features.get("mule_account", False):
            score += 35
            reasons.append("Receiver is linked to a known mule-account relationship")

        # Merchant risk score
        merchant_risk = features.get("merchant_risk_score", 0)
        if merchant_risk > 50:
            score += min(25, merchant_risk * 0.3)
            reasons.append(f"Merchant has elevated risk score: {merchant_risk}")
        elif merchant_risk > 20:
            score += min(10, merchant_risk * 0.15)
            reasons.append(f"Merchant has moderate risk score: {merchant_risk}")

        # Fraud cluster connections
        fraud_neighbors = features.get("fraud_neighbors", 0)
        if fraud_neighbors > 0:
            cluster_score = min(30, fraud_neighbors * 15)
            score += cluster_score
            reasons.append(f"Merchant linked to {fraud_neighbors} fraud cluster(s)")

        # Shared devices
        shared_devices = features.get("shared_device_count", 0)
        if shared_devices > 1:
            device_score = min(20, (shared_devices - 1) * 10)
            score += device_score
            reasons.append(f"Device shared by {shared_devices} users (suspicious)")

        # Shared blacklisted receivers
        shared_receivers = features.get("shared_receivers", 0)
        if shared_receivers > 0:
            receiver_score = min(25, shared_receivers * 12)
            score += receiver_score
            reasons.append(f"User has paid {shared_receivers} blacklisted merchant(s)")

        # Cap at 100
        score = min(100.0, score)

        if not reasons:
            reasons.append("No suspicious graph relationships found")

        elapsed = (time.perf_counter() - start) * 1000

        return AgentResult(
            agent_name=self._name,
            risk_score=round(score, 2),
            reason=reasons[0] if reasons else "Clean graph profile",
            details={
                "all_reasons": reasons,
                "merchant_risk_score": merchant_risk,
                "receiver_blacklisted": features.get("receiver_blacklisted", False),
                "shared_device_count": shared_devices,
                "fraud_neighbors": fraud_neighbors,
                "shared_receivers": shared_receivers,
                "connected_entity_count": int(features.get("connected_entity_count", 0)),
                "mule_account": bool(features.get("mule_account", False)),
            },
            latency_ms=round(elapsed, 2),
        )
