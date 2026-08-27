"""
FIGMENT API — Health Endpoint.
"""

from fastapi import APIRouter, Depends
from app.schemas.response import HealthResponse
from app.dependencies import get_mongodb, get_redis, get_neo4j
from app.config import settings
from app.models.model_registry import registry

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="System Health Check",
    description="Check connectivity status of MongoDB, Redis, and Neo4j.",
)
async def health_check(
    mongodb=Depends(get_mongodb),
    redis=Depends(get_redis),
    neo4j=Depends(get_neo4j),
) -> HealthResponse:
    """Return health status of database connections."""
    return HealthResponse(
        status="healthy",
        mongodb="connected" if mongodb.is_connected else "in-memory-fallback",
        redis="connected" if redis.is_connected else "in-memory-fallback",
        neo4j="connected" if neo4j.is_connected else "in-memory-fallback",
        version=settings.app_version,
        behavior_model_version=registry.get_behavior_model_version(),
    )
