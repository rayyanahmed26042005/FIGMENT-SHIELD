"""
FIGMENT Services — Transaction Service.
Main orchestrator for real-time UPI fraud detection.
Runs feature extraction, 4 agents in parallel, risk fusion, decisioning, explainability, and storage updates.
"""

import asyncio
import time
from typing import Dict, Any, Optional, List

from app.schemas.transaction import InteractionInfo, TransactionRequest
from app.schemas.response import (
    FraudAnalysisResponse,
    AgentScores,
    Decision,
)
from app.schemas.fraud import FraudLog, AgentResult
from app.feature_engineering.extractor import FeatureExtractor
from app.agents.pattern.service import PatternAgent
from app.agents.behavior.service import BehaviorAgent
from app.agents.network.service import NetworkAgent
from app.agents.biometric.service import BiometricAgent
from app.fusion.risk_engine import RiskFusionEngine
from app.fusion.threshold_engine import ThresholdEngine
from app.fusion.explainability import ExplainabilityEngine
from app.database.repositories import TransactionRepository, UserRepository
from app.database.redis_cache import RedisCache
from app.database.neo4j_db import Neo4jClient
from app.models.model_registry import registry
from app.services.baseline_cache import BaselineCacheService
from app.services.merchant_intelligence import MerchantIntelligenceService
from app.utils.background import spawn
from app.utils.hashing import hash_receiver_id
from app.utils.logger import get_logger
from app.utils.metrics import collector as metrics_collector

logger = get_logger(__name__)


class TransactionService:
    """
    Transaction Service — Main execution pipeline for fraud analysis.
    Target latency budget: 5–20ms.
    """

    def __init__(
        self,
        pattern_agent: PatternAgent,
        behavior_agent: BehaviorAgent,
        network_agent: NetworkAgent,
        biometric_agent: BiometricAgent,
        feature_extractor: FeatureExtractor,
        risk_engine: RiskFusionEngine,
        threshold_engine: ThresholdEngine,
        explainability_engine: ExplainabilityEngine,
        transaction_repo: TransactionRepository,
        user_repo: UserRepository,
        cache: RedisCache,
        graph_db: Neo4jClient,
        baseline_cache: BaselineCacheService,
        merchant_intelligence: Optional[MerchantIntelligenceService] = None,
        contact_repo=None,
    ):
        self.pattern_agent = pattern_agent
        self.behavior_agent = behavior_agent
        self.network_agent = network_agent
        self.biometric_agent = biometric_agent
        self.feature_extractor = feature_extractor
        self.risk_engine = risk_engine
        self.threshold_engine = threshold_engine
        self.explainability_engine = explainability_engine
        self.transaction_repo = transaction_repo
        self.user_repo = user_repo
        self.cache = cache
        self.graph_db = graph_db
        self.baseline_cache = baseline_cache
        self.merchant_intelligence = merchant_intelligence
        self.contact_repo = contact_repo

    async def analyze_transaction(
        self, transaction: TransactionRequest
    ) -> FraudAnalysisResponse:
        """
        Analyze an incoming transaction for fraud in millisecond timeline.
        """
        start_time = time.perf_counter()

        # ── 1. Fetch User Profile, Cache Data, Graph & Merchant Data ────
        # All four are independent reads, so they overlap rather than stacking
        # their latencies.
        user_profile_task = self.user_repo.get_user(transaction.user_id)
        cache_data_task = self.baseline_cache.load(transaction.user_id)
        graph_data_task = self.graph_db.get_full_network_features(
            merchant_vpa=transaction.receiver_vpa,
            device_id=transaction.device.device_id,
            user_id=transaction.user_id,
        )
        merchant_task = self._lookup_merchant(transaction)

        user_profile, cache_data, graph_data, merchant_data = await asyncio.gather(
            user_profile_task, cache_data_task, graph_data_task, merchant_task
        )

        # ── 2. Feature Extraction ─────────────────────────────
        extracted_features = self.feature_extractor.extract_all(
            transaction=transaction,
            user_profile=user_profile,
            cache_data=cache_data,
            graph_data=graph_data,
            merchant_data=merchant_data,
        )

        # The explicit app contact hint wins over inferred payment history. It
        # also prevents a saved payee being described as a first-time receiver.
        contact_context = self.baseline_cache.resolve_contact_status(transaction, cache_data)
        extracted_features["contact"] = contact_context
        if contact_context.get("receiver_in_contacts") is True:
            extracted_features["behavioral"]["receiver_seen_before"] = True
            extracted_features["behavioral"]["merchant_seen_before"] = True

        # ── 3. Parallel Agent Execution ────────────────────────
        pattern_task = self.pattern_agent.predict(extracted_features["pattern"])
        behavior_task = self.behavior_agent.predict(extracted_features["behavioral"])
        network_task = self.network_agent.predict(extracted_features["network"])
        pattern_res, behavior_res, network_res = await asyncio.gather(
            pattern_task, behavior_task, network_task
        )
        # Biometric signals are simulated in this build, so they are excluded
        # from the demo decision rather than inventing a default risk score.
        biometric_res = AgentResult(
            agent_name="Biometric",
            risk_score=0.0,
            reason="Biometric analysis is disabled for this demo",
            details={"disabled": True, "all_reasons": []},
            latency_ms=0.0,
        )

        agent_results: List[AgentResult] = [
            pattern_res,
            behavior_res,
            network_res,
            biometric_res,
        ]

        agent_scores_dict = {
            "pattern": pattern_res.risk_score,
            "behavior": behavior_res.risk_score,
            "network": network_res.risk_score,
            "biometric": biometric_res.risk_score,
        }

        # ── 4. Risk Fusion & Rule Evaluation ───────────────────
        final_risk_score, rule_bonus, rules_triggered, weighted_contributions = (
            self.risk_engine.calculate_risk(
                agent_scores=agent_scores_dict,
                behavioral_features=extracted_features["behavioral"],
                network_features=extracted_features["network"],
                contact_features=contact_context,
            )
        )

        # ── 5. Decision Mapping ───────────────────────────────
        decision = self.threshold_engine.decide(final_risk_score)

        # ── 6. Explainability ─────────────────────────────────
        explanation = self.explainability_engine.build_explanation(
            agent_results=agent_results,
            rules_triggered=rules_triggered,
            decision=decision,
            risk_score=final_risk_score,
            weighted_contributions=weighted_contributions,
            rule_bonus=rule_bonus,
            contact_context=contact_context,
        )
        reasons = explanation.top_reasons

        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)

        # Observability is recorded here, on the response path, because this is
        # the only place the true serving latency is known. It is two O(1)
        # operations, so it costs nothing measurable.
        metrics_collector.record(decision.value, elapsed_ms, rules_triggered)

        # ── 7. Async Post-processing (Fire-and-forget / Background task) ──
        # Via background.spawn, not a bare create_task: the loop keeps only a
        # weak reference to a task, so a discarded handle can be collected while
        # still suspended on an await. Everything durable about this request —
        # fraud log, transaction record, interaction event, baseline learning —
        # lives in here, and losing it would be silent because the API has
        # already answered.
        spawn(
            self._post_process(
                transaction=transaction,
                decision=decision,
                risk_score=final_risk_score,
                agent_results=agent_results,
                rule_bonus=rule_bonus,
                rules_triggered=rules_triggered,
                latency_ms=elapsed_ms,
                extracted_features=extracted_features,
            ),
            name=f"post_process:{transaction.transaction_id}",
        )

        return FraudAnalysisResponse(
            transaction_id=transaction.transaction_id,
            decision=decision,
            risk_score=final_risk_score,
            latency_ms=elapsed_ms,
            agent_scores=AgentScores(**agent_scores_dict),
            reasons=reasons,
            rule_bonus=rule_bonus,
            rules_triggered=rules_triggered,
            weighted_contributions=weighted_contributions,
            explanation=explanation,
            model_version=registry.get_behavior_model_version(),
        )

    async def _lookup_merchant(
        self, transaction: TransactionRequest
    ) -> Optional[Dict[str, Any]]:
        """Resolve merchant reputation, or ``None`` when the service is absent.

        Returning ``None`` rather than a synthetic "unknown" result keeps the
        feature extractor's own default reachable, so a deployment without
        merchant intelligence behaves exactly as it did before rather than being
        told every merchant is unknown.
        """
        if self.merchant_intelligence is None:
            return None
        return await self.merchant_intelligence.lookup(
            receiver_vpa=transaction.receiver_vpa,
            merchant_name=transaction.merchant_name,
        )

    async def _post_process(
        self,
        transaction: TransactionRequest,
        decision: Decision,
        risk_score: float,
        agent_results: List[AgentResult],
        rule_bonus: float,
        rules_triggered: List[str],
        latency_ms: float,
        extracted_features: Dict[str, Any],
    ):
        """Persist the decision and update caches, off the response path.

        Every write here happens after the API has already answered, so a slow
        or unavailable datastore delays learning rather than the payment.
        """
        try:
            fraud_log = FraudLog(
                transaction_id=transaction.transaction_id,
                user_id=transaction.user_id,
                timestamp=transaction.timestamp,
                amount=transaction.amount,
                receiver_vpa=transaction.receiver_vpa,
                risk_score=risk_score,
                decision=decision.value,
                agent_results=agent_results,
                rule_bonus=rule_bonus,
                rules_triggered=rules_triggered,
                latency_ms=latency_ms,
                features=extracted_features,
                model_version=registry.get_behavior_model_version(),
            )
            interaction_event = {
                "transaction_id": transaction.transaction_id,
                "user_id": transaction.user_id,
                "timestamp": transaction.timestamp,
                "decision": decision.value,
                "interaction": (transaction.interaction or InteractionInfo()).model_dump(),
                "derived_scores": {
                    key: extracted_features["behavioral"].get(key, 0.0)
                    for key in (
                        "hesitation_score", "navigation_uncertainty",
                        "interaction_anomaly_score", "edit_ratio", "recipient_uncertainty",
                    )
                },
            }

            # Independent writes, so issue them concurrently rather than in
            # sequence — three round trips become one.
            await asyncio.gather(
                self.transaction_repo.save_fraud_log(fraud_log),
                self.transaction_repo.save_transaction(transaction.model_dump()),
                self.transaction_repo.save_interaction_event(interaction_event),
                return_exceptions=True,
            )

            # Learn only from allowed transactions. A challenged transaction is
            # never learned until a separate legitimate-confirmation workflow
            # explicitly replays it as ALLOW; a blocked one never is.
            #
            # touch_counters lives inside the ALLOW branch on purpose. The
            # velocity counters it writes are read back as ``transaction_count_1h``
            # and ``transaction_count_24h``, which are two of the 21 Behavior
            # features — so advancing them is a baseline update, and §9 says a
            # BLOCK must never update the baseline and a CHALLENGE must not do so
            # automatically. It previously ran above this branch, which meant a
            # blocked attempt raised the velocity the *next* transaction was
            # scored against.
            #
            # The trade-off is real and worth stating: a burst of blocked attempts
            # no longer inflates velocity, so repeated-attempt bursts are caught
            # by the graph and rule engine rather than by the velocity features.
            if decision == Decision.ALLOW:
                await self.baseline_cache.touch_counters(transaction)
                await self._learn_from_allow(transaction)
            elif decision == Decision.CHALLENGE:
                await self.baseline_cache.record_challenge(transaction)

        except Exception as e:
            logger.error(f"Error in async post-processing: {e}")

    async def _learn_from_allow(self, transaction: TransactionRequest) -> None:
        """Apply the ALLOW baseline-update rules across cache and durable stores."""
        tasks = [
            self.user_repo.update_user_after_transaction(
                user_id=transaction.user_id, city=transaction.location.city,
                device_id=transaction.device.device_id, merchant_name=transaction.merchant_name,
                receiver_vpa=transaction.receiver_vpa, amount=transaction.amount,
                network_type=transaction.network.network_type,
            ),
            self.baseline_cache.record_allow(transaction),
            self.transaction_repo.update_receiver_history(
                hash_receiver_id(transaction.receiver_vpa),
                transaction.amount,
                transaction.timestamp,
            ),
        ]
        if self.contact_repo is not None:
            tasks.append(
                self.contact_repo.add_contact(
                    transaction.user_id,
                    hash_receiver_id(transaction.receiver_vpa),
                    transaction.timestamp,
                )
            )

        results = await asyncio.gather(*tasks, return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                logger.warning("ALLOW post-processing step failed: %s", result)
