"""
FIGMENT Dependencies — Dependency Injection container.
Initializes database connections, singletons, agents, and services.
"""

from fastapi import Request
from app.database.mongodb import MongoDBClient
from app.database.redis_cache import RedisCache
from app.database.neo4j_db import Neo4jClient
from app.database.repositories import (
    TransactionRepository,
    UserRepository,
    MerchantRepository,
)
from app.feature_engineering.extractor import FeatureExtractor
from app.agents.pattern.service import PatternAgent
from app.agents.behavior.service import BehaviorAgent
from app.agents.network.service import NetworkAgent
from app.agents.biometric.service import BiometricAgent
from app.fusion.risk_engine import RiskFusionEngine
from app.fusion.threshold_engine import ThresholdEngine
from app.fusion.explainability import ExplainabilityEngine
from app.services.transaction_service import TransactionService
from app.services.user_service import UserService
from app.services.simulation_service import SimulationService


def get_transaction_service(request: Request) -> TransactionService:
    """Dependency helper for TransactionService."""
    return request.app.state.transaction_service


def get_user_service(request: Request) -> UserService:
    """Dependency helper for UserService."""
    return request.app.state.user_service


def get_simulation_service(request: Request) -> SimulationService:
    """Dependency helper for SimulationService."""
    return request.app.state.simulation_service


def get_mongodb(request: Request) -> MongoDBClient:
    """Dependency helper for MongoDBClient."""
    return request.app.state.mongodb


def get_redis(request: Request) -> RedisCache:
    """Dependency helper for RedisCache."""
    return request.app.state.redis


def get_neo4j(request: Request) -> Neo4jClient:
    """Dependency helper for Neo4jClient."""
    return request.app.state.neo4j
