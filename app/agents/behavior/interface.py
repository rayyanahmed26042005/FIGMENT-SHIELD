"""
FIGMENT Behavior Agent — Interface definition.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any
from app.schemas.fraud import AgentResult


class BehaviorAgentInterface(ABC):
    """
    Abstract interface for the Behavior Agent.
    Detects anomalous transaction behavior based on user history.

    Contract:
        predict(features: dict) -> AgentResult
    """

    @abstractmethod
    async def predict(self, features: Dict[str, Any]) -> AgentResult:
        """
        Analyze behavioral features and return an anomaly assessment.

        Args:
            features: Dictionary of behavioral features from the feature extractor.

        Returns:
            AgentResult with risk_score (0-100), reason, and details.
        """
        ...
