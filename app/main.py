"""
FIGMENT — FastAPI Entry Point.
Production-Style UPI Fraud Detection Middleware.
"""

from contextlib import asynccontextmanager

import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.middleware import TraceLoggingMiddleware
from app.models.model_registry import registry

from app.config import settings
from app.api import api_router
from app.database.mongodb import MongoDBClient
from app.database.redis_cache import RedisCache
from app.database.neo4j_db import Neo4jClient
from app.database.repositories import (
    TransactionRepository,
    UserRepository,
    MerchantRepository,
    BaselineRepository,
    ContactRepository,
)
from app.feature_engineering.extractor import FeatureExtractor
from app.agents.pattern.service import PatternAgent
from app.agents.behavior.service import BehaviorAgent
from app.agents.network.service import NetworkAgent
from app.agents.biometric.service import BiometricAgent
from app.fusion.risk_engine import RiskFusionEngine
from app.fusion.threshold_engine import ThresholdEngine
from app.fusion.explainability import ExplainabilityEngine
from app.services.baseline_cache import BaselineCacheService
from app.services.merchant_intelligence import MerchantIntelligenceService
from app.services.transaction_service import TransactionService
from app.services.user_service import UserService
from app.services.simulation_service import SimulationService
from app.utils.background import drain
from app.utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application Lifespan Context Manager.
    Initializes DB clients, singletons, agents, and services on startup.
    Gracefully closes connections on shutdown.
    """
    logger.info("Initializing FIGMENT Backend...")

    # 1. Database Connections
    mongodb = MongoDBClient(settings.mongo_uri, settings.mongo_db_name)
    if settings.use_mongo:
        await mongodb.connect()

    redis = RedisCache(settings.redis_url)
    if settings.use_redis:
        await redis.connect()

    neo4j = Neo4jClient(
        settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password
    )
    if settings.use_neo4j:
        await neo4j.connect()

    # 2. Repositories
    transaction_repo = TransactionRepository(mongodb)
    user_repo = UserRepository(mongodb)
    merchant_repo = MerchantRepository(mongodb)
    baseline_repo = BaselineRepository(mongodb)
    contact_repo = ContactRepository(mongodb, redis)

    # 3. Feature Extractor & Agents
    feature_extractor = FeatureExtractor()
    pattern_agent = PatternAgent()
    behavior_agent = BehaviorAgent()
    network_agent = NetworkAgent()
    biometric_agent = BiometricAgent()

    # 4. Fusion Engines
    risk_engine = RiskFusionEngine()
    threshold_engine = ThresholdEngine()
    explainability_engine = ExplainabilityEngine()

    # 5. Core Services
    # The baseline cache owns the Redis read/write path plus rehydration from
    # MongoDB when a TTL has expired, so an expired cache never looks like a
    # brand-new user.
    baseline_cache = BaselineCacheService(
        cache=redis,
        baseline_repo=baseline_repo,
        user_repo=user_repo,
        contact_repo=contact_repo,
    )
    # Merchant reputation lookup, Redis -> MongoDB -> explicit unknown (§5).
    merchant_intelligence = MerchantIntelligenceService(
        merchant_repo=merchant_repo, cache=redis
    )
    transaction_service = TransactionService(
        pattern_agent=pattern_agent,
        behavior_agent=behavior_agent,
        network_agent=network_agent,
        biometric_agent=biometric_agent,
        feature_extractor=feature_extractor,
        risk_engine=risk_engine,
        threshold_engine=threshold_engine,
        explainability_engine=explainability_engine,
        transaction_repo=transaction_repo,
        user_repo=user_repo,
        cache=redis,
        graph_db=neo4j,
        baseline_cache=baseline_cache,
        merchant_intelligence=merchant_intelligence,
        contact_repo=contact_repo,
    )
    user_service = UserService(user_repo=user_repo)
    simulation_service = SimulationService(transaction_service=transaction_service)

    # Store in app.state for dependency injection
    app.state.mongodb = mongodb
    app.state.redis = redis
    app.state.neo4j = neo4j
    app.state.transaction_repo = transaction_repo
    app.state.user_repo = user_repo
    app.state.merchant_repo = merchant_repo
    app.state.baseline_repo = baseline_repo
    app.state.contact_repo = contact_repo
    app.state.baseline_cache = baseline_cache
    app.state.merchant_intelligence = merchant_intelligence
    app.state.feature_extractor = feature_extractor
    app.state.pattern_agent = pattern_agent
    app.state.behavior_agent = behavior_agent
    app.state.network_agent = network_agent
    app.state.biometric_agent = biometric_agent
    app.state.risk_engine = risk_engine
    app.state.threshold_engine = threshold_engine
    app.state.explainability_engine = explainability_engine
    app.state.transaction_service = transaction_service
    app.state.user_service = user_service
    app.state.simulation_service = simulation_service

    # 6. Verify Model Registry Status
    model_status = registry.get_status()
    logger.info(f"Model Registry: {model_status['models']}")
    logger.info(f"Algorithms: {model_status['algorithms']}")

    # 7. Warm the Behavior inference tables so the first transaction does not
    # pay the one-off precomputation cost. Runs off the event loop because it
    # is pure CPU work over the 200 fitted trees.
    if await asyncio.to_thread(behavior_agent.warmup):
        logger.info("Behavior fast-inference tables precomputed.")
    else:
        logger.info("Behavior fast-inference warmup skipped (heuristic or unsupported artifact).")

    logger.info("FIGMENT Backend initialization complete. Ready for transactions.")

    yield

    # Shutdown logic
    logger.info("Shutting down FIGMENT Backend...")

    # Drain before closing the clients, not after. Every fire-and-forget task
    # spawned on the response path — fraud logs, transaction records, baseline
    # learning — writes through mongodb/redis/neo4j, so closing first would make
    # in-flight tasks fail against a dead connection and lose the last few
    # transactions of every deployment. Bounded so a hung datastore cannot block
    # shutdown indefinitely.
    dropped = await drain(timeout=5.0)
    if dropped:
        logger.warning("Shutdown timed out with %d background task(s) still pending", dropped)

    await mongodb.close()
    await redis.close()
    await neo4j.close()
    logger.info("Shutdown complete.")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "FIGMENT — Production-Style UPI Fraud Detection Middleware. "
        "Evaluates transactions in 5–20ms using 4 parallel agents, "
        "risk fusion, and explainability."
    ),
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Trace ID Logging Middleware
app.add_middleware(TraceLoggingMiddleware)

# Register API Router
app.include_router(api_router)


@app.get("/", include_in_schema=False)
async def root():
    """Root redirect to Swagger UI."""
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)
