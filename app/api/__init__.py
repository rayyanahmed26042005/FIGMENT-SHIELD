from fastapi import APIRouter
from app.api.transaction import router as transaction_router
from app.api.health import router as health_router
from app.api.metrics import router as metrics_router
from app.api.simulation import router as simulation_router
from app.api.models import router as models_router
from app.api.fraud_reports import router as fraud_reports_router

api_router = APIRouter()
api_router.include_router(transaction_router, prefix="/api/v1", tags=["Transaction Analysis"])
api_router.include_router(simulation_router, prefix="/api/v1", tags=["Simulation & User Info"])
api_router.include_router(models_router, prefix="/api/v1", tags=["Model Registry & Operations"])
api_router.include_router(fraud_reports_router, prefix="/api/v1", tags=["Fraud Feedback"])
api_router.include_router(health_router, tags=["Health"])
api_router.include_router(metrics_router, tags=["Metrics"])
