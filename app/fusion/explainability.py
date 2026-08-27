"""
FIGMENT Fusion — Explainability Engine.
Collects and formats human-readable reasons from all agents.

Two entry points:

``generate_reasons``
    The original flat ``List[ReasonDetail]`` API. Kept unchanged so existing
    callers and API consumers are unaffected.

``build_explanation``
    The v1.2 structured explanation object (spec §14). It wraps the same reason
    list and adds the fusion arithmetic, the dominant driver, and a user-facing
    summary, so a decision can be audited without re-running the pipeline.
"""

from typing import Any, Dict, List, Optional

from app.schemas.fraud import AgentResult
from app.schemas.response import (
    AgentContribution,
    Decision,
    ReasonDetail,
    RiskExplanation,
)

# Rule identifier -> human sentence. Kept as a module constant so both entry
# points and any future rule audit tooling read from one source of truth.
RULE_DESCRIPTIONS: Dict[str, str] = {
    "BLACKLISTED_MERCHANT": "Receiver is a known blacklisted merchant (+30 bonus)",
    "HIGH_AMOUNT_RATIO": "Amount exceeds 5x user's average spending (+20 bonus)",
    "LARGE_AMOUNT_CHALLENGE_FLOOR": "Large amount requires a confirmation challenge",
    "KNOWN_FRAUD_NETWORK_FLOOR": "Receiver is linked to known fraud and must be blocked",
    "WARNING_DISMISSED": "User dismissed high-risk security warning (+20 bonus)",
    "MULTIPLE_AMOUNT_EDITS": "Multiple amount edits detected before confirmation (+15 bonus)",
    "LONG_CONFIRMATION_DELAY": "Prolonged dwell time / extreme hesitation on confirmation screen (+15 bonus)",
    "REPEATED_BACK_NAVIGATION": "Repeated back navigation during checkout process (+10 bonus)",
}

# What the calling UPI app should do for each outcome.
RECOMMENDED_ACTIONS: Dict[str, str] = {
    "ALLOW": "Proceed with the payment. No additional verification required.",
    "CHALLENGE": "Ask the payer for step-up verification (PIN re-entry or an explicit confirmation of the payee) before proceeding.",
    "BLOCK": "Do not process the payment. Surface the reasons to the payer and route to manual review.",
}


class ExplainabilityEngine:
    """
    Generates explainable fraud detection reasons from agent outputs.
    Every prediction stores why it was flagged, enabling audit trails
    and human review.
    """

    # Agents ordered by weight (highest contribution first)
    AGENT_PRIORITY = ["Network", "Pattern", "Behavior", "Biometric"]

    # Reasons beyond this are noise in a payment UI; the full detail still lives
    # in the persisted fraud log.
    MAX_TOP_REASONS = 8

    def generate_reasons(
        self, agent_results: List[AgentResult], rules_triggered: List[str]
    ) -> List[ReasonDetail]:
        """
        Collect and prioritize reasons from all agents.

        Args:
            agent_results: List of AgentResult from all four agents.
            rules_triggered: List of rule names that triggered bonuses.

        Returns:
            Sorted list of ReasonDetail objects, most important first.
        """
        reasons = []

        # Sort agents by priority (highest weight first)
        sorted_results = sorted(
            agent_results,
            key=lambda r: self._agent_priority_index(r.agent_name),
        )

        for result in sorted_results:
            # Only include reasons from agents that flagged something
            if result.risk_score > 5:
                # Primary reason
                reasons.append(
                    ReasonDetail(agent=result.agent_name, reason=result.reason)
                )

                # Additional reasons from details
                all_reasons = result.details.get("all_reasons", [])
                for extra_reason in all_reasons[1:4]:  # Max 3 extra reasons per agent
                    reasons.append(
                        ReasonDetail(agent=result.agent_name, reason=extra_reason)
                    )

        # Add rule-triggered reasons
        for rule in rules_triggered:
            description = RULE_DESCRIPTIONS.get(rule, f"Rule triggered: {rule}")
            reasons.append(ReasonDetail(agent="RuleEngine", reason=description))

        return reasons

    def build_explanation(
        self,
        agent_results: List[AgentResult],
        rules_triggered: List[str],
        decision: Decision,
        risk_score: float,
        weighted_contributions: Optional[Dict[str, Any]] = None,
        rule_bonus: float = 0.0,
        contact_context: Optional[Dict[str, Any]] = None,
    ) -> RiskExplanation:
        """Build the structured explanation object for a scored transaction.

        The reason list is deliberately the same one ``generate_reasons``
        produces, so the flat ``reasons`` field on the API response and the
        ``explanation.top_reasons`` field can never disagree.
        """
        contributions = (weighted_contributions or {}).get("agents", {}) or {}
        agent_breakdown = {
            name: self._as_contribution(payload)
            for name, payload in contributions.items()
        }

        reasons = self.generate_reasons(agent_results, rules_triggered)
        contact_reason = self._contact_reason(contact_context)
        if contact_reason is not None:
            reasons.append(contact_reason)

        top_reasons = reasons[: self.MAX_TOP_REASONS]
        primary_driver = self._primary_driver(
            agent_breakdown, rules_triggered, rule_bonus
        )
        decision_value = decision.value if isinstance(decision, Decision) else str(decision)

        return RiskExplanation(
            summary=self._summary(decision_value, risk_score, primary_driver, top_reasons),
            decision=decision,
            risk_score=risk_score,
            primary_driver=primary_driver,
            top_reasons=top_reasons,
            agent_breakdown=agent_breakdown,
            weighted_subtotal=float(
                (weighted_contributions or {}).get("weighted_subtotal", 0.0)
            ),
            rule_bonus=float(rule_bonus),
            rules_triggered=list(rules_triggered),
            contact_context=self._public_contact_context(contact_context),
            recommended_action=RECOMMENDED_ACTIONS.get(decision_value, ""),
        )

    # ── internals ─────────────────────────────────────────────────

    @staticmethod
    def _as_contribution(payload: Any) -> AgentContribution:
        """Accept either a plain dict from the fusion engine or a model."""
        if isinstance(payload, AgentContribution):
            return payload
        if isinstance(payload, dict):
            return AgentContribution(
                raw_score=float(payload.get("raw_score", 0.0)),
                weight=float(payload.get("weight", 0.0)),
                contribution=float(payload.get("contribution", 0.0)),
            )
        return AgentContribution()

    @staticmethod
    def _contact_reason(contact_context: Optional[Dict[str, Any]]) -> Optional[ReasonDetail]:
        """Explain the contact-book signal — including when it is reassuring.

        A payment to a saved contact is one of the strongest legitimacy signals
        a UPI app has, so it is worth surfacing even though it never lowers the
        score. Silence is reserved for the genuinely-unknown case, where saying
        anything at all would be inventing a signal.
        """
        if not contact_context:
            return None

        status = contact_context.get("receiver_in_contacts")
        if status is None:
            return None

        source = str(contact_context.get("contact_source", "UNKNOWN"))
        provenance = "reported by the app" if source == "CLIENT_HINT" else "from saved payment history"
        if status is True:
            return ReasonDetail(
                agent="ContactIntelligence",
                reason=f"Receiver is a known contact of the payer ({provenance})",
            )
        return ReasonDetail(
            agent="ContactIntelligence",
            reason=f"Receiver is not among the payer's saved contacts ({provenance})",
        )

    @staticmethod
    def _public_contact_context(
        contact_context: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Strip hashes out of the contact block before it leaves the service.

        The hashes are needed internally for cache lookups, but echoing them in
        an API response leaks a stable pseudonymous identifier for the payee to
        every client that sees the response.
        """
        if not contact_context:
            return {}
        return {
            "receiver_in_contacts": contact_context.get("receiver_in_contacts"),
            "contact_source": contact_context.get("contact_source", "UNKNOWN"),
            "contact_book_size": int(contact_context.get("contact_book_size", 0)),
        }

    def _primary_driver(
        self,
        agent_breakdown: Dict[str, AgentContribution],
        rules_triggered: List[str],
        rule_bonus: float,
    ) -> Optional[str]:
        """Name whatever put the most points on the board."""
        best_agent: Optional[str] = None
        best_contribution = 0.0
        for name, contribution in agent_breakdown.items():
            if contribution.contribution > best_contribution:
                best_agent = name
                best_contribution = contribution.contribution

        if rules_triggered and float(rule_bonus) > best_contribution:
            return f"RULE:{rules_triggered[0]}"
        if best_agent is not None and best_contribution > 0.0:
            return f"AGENT:{best_agent}"
        if rules_triggered:
            return f"RULE:{rules_triggered[0]}"
        return None

    @staticmethod
    def _summary(
        decision_value: str,
        risk_score: float,
        primary_driver: Optional[str],
        top_reasons: List[ReasonDetail],
    ) -> str:
        """One sentence a support agent or an end user can actually read."""
        headline = {
            "ALLOW": f"Low risk ({risk_score:.1f}/100) — consistent with this user's normal payment behaviour.",
            "CHALLENGE": f"Elevated risk ({risk_score:.1f}/100) — verification recommended before completing this payment.",
            "BLOCK": f"High risk ({risk_score:.1f}/100) — this payment matches known fraud patterns.",
        }.get(decision_value, f"Risk score {risk_score:.1f}/100.")

        if decision_value == "ALLOW" or not top_reasons:
            return headline

        driver = ""
        if primary_driver:
            kind, _, name = primary_driver.partition(":")
            driver = f" Largest factor: {name or kind}."
        return f"{headline}{driver} Leading reason: {top_reasons[0].reason}"

    def _agent_priority_index(self, agent_name: str) -> int:
        """Get priority index for sorting (lower = higher priority)."""
        try:
            return self.AGENT_PRIORITY.index(agent_name)
        except ValueError:
            return len(self.AGENT_PRIORITY)
