"""Shared pytest fixtures for the FIGMENT test suite.

Tests are grouped by what infrastructure they require:

``unit``          Pure Python, no artifacts, no datastores.
``model``         Needs the trained ``.joblib`` artifacts in ``app/models``.
``integration``   Needs the FastAPI app; datastores may be real or in-memory.
``live``          Needs MongoDB, Redis and Neo4j actually running.

Run only what your environment supports, e.g.::

    pytest -m "not live"
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def pytest_configure(config):
    config.addinivalue_line("markers", "unit: no external dependencies")
    config.addinivalue_line("markers", "model: requires trained model artifacts")
    config.addinivalue_line("markers", "integration: requires the FastAPI application")
    config.addinivalue_line("markers", "live: requires MongoDB, Redis and Neo4j running")


@pytest.fixture(scope="session")
def project_root() -> Path:
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def behavior_dataset_path(project_root: Path) -> Path:
    path = project_root / "datasets" / "behavior_agent_transactions.csv"
    if not path.exists():
        pytest.skip(f"Behavior dataset not found at {path}")
    return path


@pytest.fixture(scope="session")
def behavior_artifacts():
    """Return ``(model, scaler, encoder, version)`` or skip if not trained yet."""
    from app.models.model_registry import registry

    model, scaler, encoder = registry.get_behavior_model()
    if model is None or scaler is None or encoder is None:
        pytest.skip(
            "Behavior model artifacts are not present in app/models — "
            "run `python -m training.train_behavior` first."
        )
    return model, scaler, encoder, registry.get_behavior_model_version()


@pytest.fixture(scope="session")
def inference_engine(behavior_artifacts):
    """A ``BehaviorInferenceEngine`` bound to the real trained artifacts."""
    from app.agents.behavior.fast_inference import BehaviorInferenceEngine

    model, scaler, encoder, _ = behavior_artifacts
    return BehaviorInferenceEngine(model, scaler, encoder, generation=0)


@pytest.fixture(scope="session")
def feature_contract():
    """The (numerical, categorical) column order the loaded artifact expects."""
    from app.agents.behavior.service import BehaviorAgent
    from app.models.model_registry import registry

    model, scaler, encoder = registry.get_behavior_model()
    if model is None:
        pytest.skip("Behavior model artifacts are not present in app/models.")
    return BehaviorAgent._feature_contract(
        registry.get_behavior_model_version(), scaler, encoder
    )


@pytest.fixture(scope="session")
def live_services_enabled() -> bool:
    """True when the environment claims Mongo, Redis and Neo4j are all available."""
    from app.config import settings

    return bool(settings.use_mongo and settings.use_redis and settings.use_neo4j)


@pytest.fixture(scope="session")
def api_base_url() -> str:
    """Base URL of a running FIGMENT instance, for the live end-to-end tests."""
    return os.environ.get("FIGMENT_BASE_URL", "http://127.0.0.1:8000")
