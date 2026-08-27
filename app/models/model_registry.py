"""
FIGMENT Model Registry — In-Memory Model Cache & Hot-Reload Manager.
Loads all serialized ML artifacts into RAM once and provides thread-safe access.
"""

import os
import json
import threading
from datetime import datetime, timezone
from typing import Dict, Any, Optional, Tuple
import joblib

from app.utils.logger import get_logger

logger = get_logger(__name__)

MODELS_DIR = os.path.dirname(os.path.abspath(__file__))


class ModelRegistry:
    """
    Singleton in-memory model registry.
    Caches ML models, scalers, encoders, and vectorizers.
    Supports dynamic hot-reloading via API without restarting the backend.
    """

    _instance: Optional["ModelRegistry"] = None
    _lock: threading.Lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super(ModelRegistry, cls).__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._pattern_model = None
        self._pattern_vectorizer = None

        self._behavior_model = None
        self._behavior_scaler = None
        self._behavior_encoder = None
        self._behavior_model_version = "heuristic"
        self._behavior_feature_contract: Optional[Dict[str, Any]] = None

        self._biometric_model = None
        self._biometric_scaler = None

        self._loaded_at: Optional[str] = None
        self._load_errors: Dict[str, str] = {}
        # Incremented on every load so derived caches (e.g. the Behavior
        # fast-inference tables) can detect a hot reload and rebuild.
        self._generation: int = 0
        self._initialized = True

        self.load_all()

    def load_all(self) -> Dict[str, bool]:
        """Load all available model artifacts from disk into RAM."""
        status = {}
        # Drop the cached manifest so a reload re-reads it from disk.
        self._behavior_feature_contract = None

        # 1. Pattern Agent Artifacts
        try:
            p_model_path = os.path.join(MODELS_DIR, "pattern_model.joblib")
            p_vec_path = os.path.join(MODELS_DIR, "pattern_vectorizer.joblib")
            if os.path.exists(p_model_path) and os.path.exists(p_vec_path):
                self._pattern_model = joblib.load(p_model_path)
                self._pattern_vectorizer = joblib.load(p_vec_path)
                status["pattern"] = True
                logger.info("Pattern Agent ML model and vectorizer loaded into memory.")
            else:
                status["pattern"] = False
                logger.info("Pattern Agent artifacts not found on disk, running in heuristic mode.")
        except Exception as e:
            status["pattern"] = False
            self._load_errors["pattern"] = str(e)
            logger.error(f"Error loading Pattern Agent model: {e}")

        # 2. Behavior Agent artifacts: prefer the current personal-behaviour
        # Isolation Forest, then retain old artifacts for compatibility.
        try:
            b_model_path = os.path.join(MODELS_DIR, "behavior_model_v1_3.joblib")
            version = "1.3.0"
            if not os.path.exists(b_model_path):
                b_model_path = os.path.join(MODELS_DIR, "behavior_model_v1_2.joblib")
                version = "1.2.0"
            if not os.path.exists(b_model_path):
                b_model_path = os.path.join(MODELS_DIR, "behavior_model_v1_1.joblib")
                version = "1.1.0"
            if not os.path.exists(b_model_path):
                b_model_path = os.path.join(MODELS_DIR, "behavior_model.joblib")
                version = "1.1.0-legacy"
            b_scaler_path = os.path.join(MODELS_DIR, "behavior_scaler.joblib")
            b_enc_path = os.path.join(MODELS_DIR, "behavior_encoder.joblib")
            if os.path.exists(b_model_path) and os.path.exists(b_scaler_path) and os.path.exists(b_enc_path):
                self._behavior_model = joblib.load(b_model_path)
                self._behavior_scaler = joblib.load(b_scaler_path)
                self._behavior_encoder = joblib.load(b_enc_path)
                self._behavior_model_version = version
                status["behavior"] = True
                if version in {"1.2.0", "1.3.0"}:
                    logger.info("Behavior Agent %s Isolation Forest loaded into memory.", version)
                else:
                    logger.warning("Behavior Agent v1.2 artifact is unavailable; using legacy v1.1 model compatibility mode.")
            else:
                self._behavior_model_version = "heuristic"
                status["behavior"] = False
                logger.info("Behavior Agent artifacts not found on disk, running in heuristic mode.")
        except Exception as e:
            status["behavior"] = False
            self._load_errors["behavior"] = str(e)
            logger.error(f"Error loading Behavior Agent model: {e}")

        # 3. Biometric Agent Artifacts
        try:
            bio_model_path = os.path.join(MODELS_DIR, "biometric_model.joblib")
            bio_scaler_path = os.path.join(MODELS_DIR, "biometric_scaler.joblib")
            if os.path.exists(bio_model_path) and os.path.exists(bio_scaler_path):
                self._biometric_model = joblib.load(bio_model_path)
                self._biometric_scaler = joblib.load(bio_scaler_path)
                status["biometric"] = True
                logger.info("Biometric Agent Random Forest and scaler loaded into memory.")
            else:
                status["biometric"] = False
                logger.info("Biometric Agent artifacts not found on disk, running in heuristic mode.")
        except Exception as e:
            status["biometric"] = False
            self._load_errors["biometric"] = str(e)
            logger.error(f"Error loading Biometric Agent model: {e}")

        self._loaded_at = datetime.now(timezone.utc).isoformat()
        self._generation += 1
        return status

    @property
    def generation(self) -> int:
        """Monotonic counter of how many times artifacts have been loaded."""
        return self._generation

    def reload(self) -> Dict[str, Any]:
        """Hot-reload all models from disk into RAM."""
        with self._lock:
            status = self.load_all()
            return {
                "status": "reloaded",
                "loaded_at": self._loaded_at,
                "models": status,
                "errors": self._load_errors,
            }

    def get_pattern_model(self) -> Tuple[Optional[Any], Optional[Any]]:
        """Return (pattern_model, pattern_vectorizer)."""
        return self._pattern_model, self._pattern_vectorizer

    def get_behavior_model(self) -> Tuple[Optional[Any], Optional[Any], Optional[Any]]:
        """Return (behavior_model, behavior_scaler, behavior_encoder)."""
        return self._behavior_model, self._behavior_scaler, self._behavior_encoder

    def get_behavior_model_version(self) -> str:
        """Return the loaded behavior-model contract version or ``heuristic``."""
        return self._behavior_model_version

    def get_behavior_feature_contract(self) -> Optional[Dict[str, Any]]:
        """Return the current behavior feature manifest persisted alongside the artifact.

        ``behavior_metadata.json`` is written by the training pipeline and is
        the authoritative record of the 21-feature contract (19 numerical +
        2 categorical). Reading it here keeps the serving path from having to
        import the training module to learn the column order.
        """
        if self._behavior_feature_contract is not None:
            return self._behavior_feature_contract

        path = os.path.join(MODELS_DIR, "behavior_metadata.json")
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as handle:
                contract = json.load(handle)
        except Exception as exc:
            logger.error(f"Failed to read behavior_metadata.json: {exc}")
            return None

        if not contract.get("numerical_features") or not contract.get("categorical_features"):
            logger.warning("behavior_metadata.json is missing its feature lists; ignoring.")
            return None

        self._behavior_feature_contract = contract
        return contract

    def get_biometric_model(self) -> Tuple[Optional[Any], Optional[Any]]:
        """Return (biometric_model, biometric_scaler)."""
        return self._biometric_model, self._biometric_scaler

    def get_status(self) -> Dict[str, Any]:
        """Get memory cache status of all models."""
        return {
            "loaded_at": self._loaded_at,
            "models": {
                "pattern": self._pattern_model is not None,
                "behavior": self._behavior_model is not None,
                "biometric": self._biometric_model is not None,
            },
            "algorithms": {
                "pattern": "TF-IDF + Logistic Regression" if self._pattern_model else "Rule-based Fallback",
                "behavior": "Isolation Forest + OneHot + StandardScaler" if self._behavior_model else "Heuristic Fallback",
                "biometric": "StandardScaler + Random Forest" if self._biometric_model else "Simulation Fallback",
            },
            "behavior_model_version": self._behavior_model_version,
            "errors": self._load_errors,
        }

    def get_metadata(self) -> Dict[str, Any]:
        """Read and return app/models/metadata.json."""
        meta_path = os.path.join(MODELS_DIR, "metadata.json")
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                return {"error": f"Failed to read metadata: {e}"}
        return {"error": "metadata.json not found"}


# Global singleton registry instance
registry = ModelRegistry()
