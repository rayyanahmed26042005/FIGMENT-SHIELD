"""
FIGMENT API — Model Management & Operations Endpoints.
Provides hot-reloading, status inspection, metadata querying, on-demand evaluation, and DB bootstrap.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.models.model_registry import registry
from app.dependencies import get_mongodb, get_redis, get_neo4j, get_transaction_service
from training.bootstrap_database import bootstrap_all
from training.evaluate_models import evaluate_all_models
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter()


@router.post(
    "/models/reload",
    summary="Hot-Reload ML Models",
    description="Reload all trained ML models, vectorizers, scalers, and weights into RAM without restarting FastAPI.",
)
async def reload_models(
    service=Depends(get_transaction_service),
):
    """Hot-reload models into RAM and refresh risk fusion weights."""
    try:
        # Reload model registry
        result = registry.reload()
        # Reload risk fusion weights
        updated_weights = service.risk_engine.reload_weights()
        result["weights"] = updated_weights
        logger.info("Hot-reloaded models and weights via API.")
        return result
    except Exception as e:
        logger.error(f"Failed to reload models: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Model reload failed: {str(e)}",
        )


@router.get(
    "/models/status",
    summary="Get In-Memory Model Cache Status",
    description="Check which models are currently loaded in RAM, algorithm types, and timestamp.",
)
async def get_models_status():
    """Return runtime memory status of ML models."""
    return registry.get_status()


@router.get(
    "/model-metadata",
    summary="Get Model Registry Metadata",
    description="Fetch full model metadata including version, algorithms, and evaluation metrics.",
)
async def get_model_metadata():
    """Return contents of app/models/metadata.json."""
    return registry.get_metadata()


@router.post(
    "/bootstrap",
    summary="Bootstrap Database from CSV Datasets",
    description=(
        "Load users, merchants, transactions, scam messages, and graph relationships "
        "from CSVs into MongoDB, Redis and Neo4j. Idempotent — safe to re-run.\n\n"
        "Re-running also **resets learned state**: trusted devices, cities, receivers "
        "and contact books go back to their seeded values. That is what makes it "
        "usable as a reset before a test run — pass `max_transactions=0` to restore "
        "baselines and merchant reputation while skipping the slow historical load."
    ),
)
async def run_bootstrap(
    max_transactions: int = Query(
        default=20_000,
        ge=0,
        le=100_000,
        description=(
            "Rows of behavior_agent_transactions.csv to load. Capped by default so an "
            "HTTP bootstrap returns promptly; use the CLI for the full 100k. "
            "0 loads none, which makes this a fast state reset."
        ),
    ),
    mongodb=Depends(get_mongodb),
    redis=Depends(get_redis),
    neo4j=Depends(get_neo4j),
):
    """Run database bootstrap on-demand."""
    try:
        summary = await bootstrap_all(
            mongodb=mongodb,
            redis=redis,
            neo4j=neo4j,
            # Passed straight through: 0 means zero rows, not "no limit". The
            # previous `or None` turned 0 into a full 100k load, the opposite of
            # what the caller asked for.
            transaction_limit=max_transactions,
        )
        return {
            "status": "success",
            "message": "Database bootstrapped successfully",
            "summary": summary,
        }
    except Exception as e:
        logger.error(f"Bootstrap failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database bootstrap failed: {str(e)}",
        )


@router.post(
    "/evaluate",
    summary="Run Evaluation on All Models",
    description="Execute full evaluation suite on Pattern, Behavior, and Biometric models and return metrics report.",
)
async def run_evaluation():
    """Run model evaluation pipeline."""
    try:
        report = evaluate_all_models()
        return report
    except Exception as e:
        logger.error(f"Evaluation failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Evaluation failed: {str(e)}",
        )
