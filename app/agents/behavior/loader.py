"""
FIGMENT Behavior Agent — Model loader.
Placeholder for Isolation Forest or other anomaly detection models.
"""

from typing import Any, Optional
from app.utils.logger import get_logger

logger = get_logger(__name__)


def load_isolation_model(model_path: Optional[str] = None) -> Optional[Any]:
    """
    Load the behavior anomaly detection model.

    Currently returns None (heuristic mode).
    When trained:
        import joblib
        return joblib.load(model_path)  # IsolationForest

    Args:
        model_path: Path to the serialized model file.

    Returns:
        Loaded model object, or None for heuristic mode.
    """
    if model_path:
        try:
            import joblib
            model = joblib.load(model_path)
            logger.info(f"Behavior model loaded from {model_path}")
            return model
        except Exception as e:
            logger.warning(f"Failed to load behavior model: {e}")

    logger.info("Behavior Agent running in heuristic mode (no ML model loaded)")
    return None
