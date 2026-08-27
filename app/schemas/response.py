"""
FIGMENT Schemas — API response models for fraud analysis results.
"""

from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional
from enum import Enum


class Decision(str, Enum):
    """Fraud decision outcomes."""
    ALLOW = "ALLOW"
    CHALLENGE = "CHALLENGE"
    BLOCK = "BLOCK"


class AgentScores(BaseModel):
    """Individual agent risk scores (0–100 scale)."""
    pattern: float = Field(default=0.0, ge=0, le=100, description="Pattern Agent score")
    behavior: float = Field(default=0.0, ge=0, le=100, description="Behavior Agent score")
    network: float = Field(default=0.0, ge=0, le=100, description="Network Agent score")
    biometric: float = Field(default=0.0, ge=0, le=100, description="Biometric Agent score")


class ReasonDetail(BaseModel):
    """Explainable reason from a specific agent."""
    agent: str = Field(..., description="Agent name that generated this reason")
    reason: str = Field(..., description="Human-readable explanation")


class AgentContribution(BaseModel):
    """How much a single agent actually moved the final score."""
    raw_score: float = Field(default=0.0, description="Agent's own 0–100 risk score")
    weight: float = Field(default=0.0, description="Fusion weight applied to this agent")
    contribution: float = Field(
        default=0.0, description="Points this agent added to the final score (raw_score * weight)"
    )


class WeightedContributions(BaseModel):
    """Full arithmetic of the fusion step, so a score can be re-derived by hand."""
    agents: Dict[str, AgentContribution] = Field(default_factory=dict)
    weighted_subtotal: float = Field(default=0.0, description="Sum of all agent contributions")
    rule_bonus: float = Field(default=0.0, description="Deterministic rule bonus added on top")
    final_risk_score: float = Field(default=0.0, description="Clamped final score (0–100)")


class RiskExplanation(BaseModel):
    """Structured explanation object (spec §14).

    ``reasons`` on the response stays a flat list for backward compatibility;
    this object is the auditable version — it says which agent dominated, what
    the arithmetic was, and what the user-facing message should be.
    """
    summary: str = Field(default="", description="One-line, user-facing summary")
    decision: Decision = Field(default=Decision.ALLOW)
    risk_score: float = Field(default=0.0, ge=0, le=100)
    primary_driver: Optional[str] = Field(
        default=None, description="Agent or rule responsible for the largest share of the score"
    )
    top_reasons: List[ReasonDetail] = Field(
        default_factory=list, description="Prioritized reasons, most important first"
    )
    agent_breakdown: Dict[str, AgentContribution] = Field(default_factory=dict)
    weighted_subtotal: float = Field(default=0.0)
    rule_bonus: float = Field(default=0.0)
    rules_triggered: List[str] = Field(default_factory=list)
    contact_context: Dict[str, Any] = Field(
        default_factory=dict, description="Contact-book signal used for explainability only"
    )
    recommended_action: str = Field(
        default="", description="What the calling app should do next"
    )


class FraudAnalysisResponse(BaseModel):
    """
    Complete fraud analysis response returned by POST /api/v1/analyze.
    Includes decision, risk score, per-agent scores, and explainability reasons.
    """
    transaction_id: str = Field(..., description="Transaction identifier")
    decision: Decision = Field(..., description="Final decision: ALLOW, CHALLENGE, or BLOCK")
    risk_score: float = Field(..., ge=0, le=100, description="Composite risk score (0–100)")
    latency_ms: float = Field(default=0.0, description="Total processing latency in milliseconds")
    agent_scores: AgentScores = Field(default_factory=AgentScores, description="Per-agent breakdown")
    reasons: List[ReasonDetail] = Field(default_factory=list, description="Explainability reasons")
    rule_bonus: float = Field(default=0.0, description="Total rule-based bonus applied")
    rules_triggered: List[str] = Field(default_factory=list, description="List of rules that triggered")
    weighted_contributions: Optional[WeightedContributions] = Field(
        default=None, description="Per-agent weighted contribution arithmetic"
    )
    explanation: Optional[RiskExplanation] = Field(
        default=None, description="Structured explainability object"
    )
    model_version: str = Field(
        default="heuristic", description="Behavior model version that produced this score"
    )

    model_config = {
        "protected_namespaces": (),
        "json_schema_extra": {
            "examples": [
                {
                    "transaction_id": "TXN123",
                    "decision": "CHALLENGE",
                    "risk_score": 62.3,
                    "latency_ms": 11,
                    "agent_scores": {
                        "pattern": 24,
                        "behavior": 18,
                        "network": 14,
                        "biometric": 6,
                    },
                    "reasons": [
                        {"agent": "Pattern", "reason": "Merchant not seen before"},
                        {"agent": "Behavior", "reason": "Late-night transaction"},
                        {"agent": "Pattern", "reason": "Contains cashback keywords"},
                    ],
                    "rule_bonus": 10.0,
                    "rules_triggered": ["LATE_NIGHT"],
                    "model_version": "1.2.0",
                }
            ]
        },
    }


class SimulationResponse(BaseModel):
    """Response from the simulation endpoint."""
    count: int = Field(..., description="Number of transactions generated")
    results: List[FraudAnalysisResponse] = Field(
        default_factory=list, description="Analysis results for each transaction"
    )
    summary: dict = Field(default_factory=dict, description="Summary statistics")


class HealthResponse(BaseModel):
    """Health check response."""
    status: str = Field(default="healthy")
    mongodb: str = Field(default="disconnected")
    redis: str = Field(default="disconnected")
    neo4j: str = Field(default="disconnected")
    version: str = Field(default="1.0.0")
    behavior_model_version: str = Field(default="heuristic")


class MetricsResponse(BaseModel):
    """Metrics endpoint response."""
    total_requests: int = Field(default=0)
    average_latency_ms: float = Field(default=0.0)
    decisions: dict = Field(default_factory=dict)
    cache_hit_rate: float = Field(default=0.0)
    uptime_seconds: float = Field(default=0.0)
