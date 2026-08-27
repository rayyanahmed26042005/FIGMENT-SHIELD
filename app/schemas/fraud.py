"""
FIGMENT Schemas — Fraud log and agent result models.
"""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
from app.schemas.transaction import InteractionInfo


class AgentResult(BaseModel):
    """Standardized output from any agent's predict() method."""
    agent_name: str = Field(..., description="Name of the agent")
    risk_score: float = Field(default=0.0, ge=0, le=100, description="Risk score (0–100)")
    reason: str = Field(default="", description="Primary reason for the score")
    details: Dict[str, Any] = Field(
        default_factory=dict, description="Agent-specific details (keywords, features, etc.)"
    )
    latency_ms: float = Field(default=0.0, description="Agent processing time in ms")


class FraudLog(BaseModel):
    """
    Complete fraud decision record stored in MongoDB.
    Used for audit, explainability, and model retraining.
    """
    transaction_id: str = Field(..., description="Transaction identifier")
    user_id: str = Field(..., description="User identifier")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    amount: float = Field(default=0.0)
    receiver_vpa: str = Field(default="")
    risk_score: float = Field(default=0.0, description="Final composite risk score")
    decision: str = Field(default="ALLOW", description="ALLOW, CHALLENGE, or BLOCK")
    agent_results: List[AgentResult] = Field(
        default_factory=list, description="Individual agent outputs"
    )
    rule_bonus: float = Field(default=0.0, description="Total rule bonus applied")
    rules_triggered: List[str] = Field(default_factory=list, description="Rules that fired")
    latency_ms: float = Field(default=0.0, description="Total pipeline latency")
    features: Dict[str, Any] = Field(
        default_factory=dict, description="Extracted feature snapshot for retraining"
    )
    model_version: str = Field(
        default="heuristic",
        description=(
            "Behavior model version that produced this decision. Recorded per row "
            "so an audit can tell which artifact scored a historical transaction."
        ),
    )

    model_config = {"protected_namespaces": ()}


class FraudReportRequest(BaseModel):
    """Confirmed-fraud feedback retained for future offline retraining only."""
    transaction_id: str = Field(..., min_length=1)
    fraud_scenario: str = Field(default="UNSPECIFIED", max_length=100)
    user_confirmed: bool = Field(default=True)
    interaction: InteractionInfo = Field(default_factory=InteractionInfo)
