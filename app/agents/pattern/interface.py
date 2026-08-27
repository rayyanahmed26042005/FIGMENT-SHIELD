"""
FIGMENT Pattern Agent — Interface definition.
All pattern detection implementations must implement this ABC.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any
from app.schemas.fraud import AgentResult


class PatternAgentInterface(ABC):
    """
    Abstract interface for the Pattern Agent.
    Detects scam patterns in transaction messages using text analysis.

    Contract:
        predict(features: dict) -> AgentResult

    The API layer never knows which ML library is inside.
    """

    @abstractmethod
    async def predict(self, features: Dict[str, Any]) -> AgentResult:
        """
        Analyze pattern features and return a risk assessment.

        Args:
            features: Dictionary of pattern features from the feature extractor.

        Returns:
            AgentResult with risk_score (0-100), reason, and details.
        """
        ...
