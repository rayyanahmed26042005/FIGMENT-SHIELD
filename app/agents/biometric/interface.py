"""
FIGMENT Biometric Agent — Interface definition.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any
from app.schemas.fraud import AgentResult


class BiometricAgentInterface(ABC):
    """
    Abstract interface for the Biometric Agent.
    Detects identity mismatches via typing/touch pattern analysis.

    Contract:
        predict(features: dict) -> AgentResult
    """

    @abstractmethod
    async def predict(self, features: Dict[str, Any]) -> AgentResult:
        """
        Analyze biometric features and return identity match assessment.

        Args:
            features: Dictionary of biometric features (typing speed, pressure, etc).

        Returns:
            AgentResult with risk_score (0-100), reason, and details.
        """
        ...
