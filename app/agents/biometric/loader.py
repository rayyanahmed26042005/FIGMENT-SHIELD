"""
FIGMENT Biometric Agent — Model loader.
Placeholder for biometric pattern matching model.
"""

from typing import Any, Optional
from app.utils.logger import get_logger

logger = get_logger(__name__)


def load_biometric_model(model_path: Optional[str] = None) -> Optional[Any]:
    """
    Load the biometric matching model.

    Currently returns None (simulation mode).
    When trained, load a keystroke dynamics classifier.

    Args:
        model_path: Path to the serialized model file.

    Returns:
        Loaded model object, or None for simulation mode.
    """
    if model_path:
        try:
            import joblib
            model = joblib.load(model_path)
            logger.info(f"Biometric model loaded from {model_path}")
            return model
        except Exception as e:
            logger.warning(f"Failed to load biometric model: {e}")

    logger.info("Biometric Agent running in simulation mode (no ML model loaded)")
    return None
