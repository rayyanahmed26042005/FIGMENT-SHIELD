"""
FIGMENT Fusion — Threshold Engine.
Maps composite risk scores to final decisions: ALLOW, CHALLENGE, or BLOCK.
"""

from app.config import settings
from app.schemas.response import Decision
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ThresholdEngine:
    """
    Decision engine mapping risk scores to outcomes.

    Thresholds (configurable via .env):
        0–34  → ALLOW
        35–74 → CHALLENGE
        75–100 → BLOCK
    """

    def __init__(self):
        self._allow_threshold = settings.threshold_allow
        self._challenge_threshold = settings.threshold_challenge

    def decide(self, risk_score: float) -> Decision:
        """
        Map a risk score to a decision.

        Args:
            risk_score: Composite risk score (0-100).

        Returns:
            Decision enum: ALLOW, CHALLENGE, or BLOCK.
        """
        if risk_score <= self._allow_threshold:
            return Decision.ALLOW
        elif risk_score <= self._challenge_threshold:
            return Decision.CHALLENGE
        else:
            return Decision.BLOCK

    def update_thresholds(self, allow: int, challenge: int):
        """Update decision thresholds dynamically."""
        if not (0 < allow < challenge < 100):
            raise ValueError(
                f"Invalid thresholds: allow={allow}, challenge={challenge}. "
                f"Must satisfy 0 < allow < challenge < 100."
            )
        self._allow_threshold = allow
        self._challenge_threshold = challenge
        logger.info(
            f"Thresholds updated: ALLOW≤{allow}, "
            f"CHALLENGE≤{challenge}, BLOCK>{challenge}"
        )
