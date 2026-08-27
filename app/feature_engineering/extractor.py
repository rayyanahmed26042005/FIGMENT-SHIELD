"""
FIGMENT Feature Engineering — Main feature extractor orchestrating all pipelines.
Creates 35+ features before agents run.
"""

from typing import Dict, Any, Optional

from app.schemas.transaction import TransactionRequest
from app.schemas.user import UserProfile
from app.feature_engineering.pattern_features import extract_pattern_features
from app.feature_engineering.behavioral_features import extract_behavioral_features
from app.feature_engineering.biometric_features import extract_biometric_features
from app.services.merchant_intelligence import MerchantIntelligenceService
from app.utils.logger import get_logger
from app.utils.timers import Timer

logger = get_logger(__name__)


class FeatureExtractor:
    """
    Main feature extraction orchestrator.
    Combines pattern, behavioral, and biometric feature pipelines into
    a unified feature dictionary consumed by all four agents.
    """

    def extract_all(
        self,
        transaction: TransactionRequest,
        user_profile: Optional[UserProfile] = None,
        cache_data: Optional[Dict[str, Any]] = None,
        graph_data: Optional[Dict[str, Any]] = None,
        merchant_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Run all feature extraction pipelines and merge results.

        Args:
            transaction: Incoming transaction request.
            user_profile: User profile from MongoDB/memory.
            cache_data: Recent transaction data from Redis/cache.
            graph_data: Graph features from Neo4j/in-memory graph.
            merchant_data: Merchant reputation from the Redis/MongoDB lookup.

        Returns:
            Unified feature dictionary with 35+ features grouped by agent type.
        """
        with Timer("feature_extraction") as t:
            # Pattern features (message analysis)
            pattern_features = extract_pattern_features(transaction.message)

            # Behavioral features (time, amount, history)
            behavioral_features = extract_behavioral_features(
                transaction=transaction,
                user_profile=user_profile,
                cache_data=cache_data,
            )

            # Biometric features (simulated)
            biometric_features = extract_biometric_features(
                user_id=transaction.user_id,
                device_id=transaction.device.device_id,
            )

            # Graph/network features (from graph DB or in-memory)
            network_features = graph_data or {
                "merchant_risk_score": 0.0,
                "receiver_blacklisted": False,
                "shared_device_count": 0,
                "shared_receivers": 0,
                "fraud_neighbors": 0,
            }

            # Merchant reputation is independent evidence about the payee, so it
            # is combined pessimistically with the graph rather than replacing it.
            if merchant_data is not None:
                network_features = MerchantIntelligenceService.merge_into_network_features(
                    network_features, merchant_data
                )

        # Debug, not info: this runs on every transaction and the number is
        # already reported in the response metadata.
        logger.debug("Feature extraction completed in %.2fms", t.elapsed_ms)

        return {
            "pattern": pattern_features,
            "behavioral": behavioral_features,
            "biometric": biometric_features,
            "network": network_features,
            "metadata": {
                "transaction_id": transaction.transaction_id,
                "user_id": transaction.user_id,
                "extraction_time_ms": round(t.elapsed_ms, 2),
            },
        }
