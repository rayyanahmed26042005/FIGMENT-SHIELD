"""
FIGMENT Network Agent — Interface definition.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any
from app.schemas.fraud import AgentResult


class NetworkAgentInterface(ABC):
    """
    Abstract interface for the Network Agent.
    Uses graph database to assess merchant/device/account fraud relationships.

    Contract:
        predict(features: dict) -> AgentResult
    """

    @abstractmethod
    async def predict(self, features: Dict[str, Any]) -> AgentResult:
        """
        Analyze network/graph features and return a risk assessment.

        Args:
            features: Dictionary of network features from graph DB lookup.

        Returns:
            AgentResult with risk_score (0-100), reason, and details.
        """
        ...
