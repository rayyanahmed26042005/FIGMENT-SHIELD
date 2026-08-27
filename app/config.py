"""
FIGMENT Configuration — Pydantic Settings with environment variable support.
All settings are loaded from .env file or environment variables.
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional


class Settings(BaseSettings):
    """Application-wide configuration loaded from environment variables."""

    # ── Application ────────────────────────────────────────────
    app_name: str = Field(default="FIGMENT", alias="APP_NAME")
    app_version: str = Field(default="1.2.0", alias="APP_VERSION")
    debug: bool = Field(default=True, alias="DEBUG")
    host: str = Field(default="0.0.0.0", alias="HOST")
    port: int = Field(default=8000, alias="PORT")

    # ── MongoDB ────────────────────────────────────────────────
    mongo_uri: str = Field(default="mongodb://localhost:27017", alias="MONGO_URI")
    mongo_db_name: str = Field(default="figment", alias="MONGO_DB_NAME")
    use_mongo: bool = Field(default=False, alias="USE_MONGO")

    # ── Redis ──────────────────────────────────────────────────
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    use_redis: bool = Field(default=False, alias="USE_REDIS")

    # ── Neo4j ──────────────────────────────────────────────────
    neo4j_uri: str = Field(default="bolt://localhost:7687", alias="NEO4J_URI")
    neo4j_user: str = Field(default="neo4j", alias="NEO4J_USER")
    neo4j_password: str = Field(default="figment_secret", alias="NEO4J_PASSWORD")
    use_neo4j: bool = Field(default=False, alias="USE_NEO4J")

    # ── Agent Weights (must sum to 1.0) ────────────────────────
    weight_pattern: float = Field(default=0.10, alias="WEIGHT_PATTERN")
    weight_behavior: float = Field(default=0.65, alias="WEIGHT_BEHAVIOR")
    weight_network: float = Field(default=0.25, alias="WEIGHT_NETWORK")
    # Biometric input is not collected reliably in this demo, so it must not
    # influence a payment decision.
    weight_biometric: float = Field(default=0.0, alias="WEIGHT_BIOMETRIC")

    # ── Risk Thresholds ────────────────────────────────────────
    threshold_allow: int = Field(default=34, alias="THRESHOLD_ALLOW")
    threshold_challenge: int = Field(default=74, alias="THRESHOLD_CHALLENGE")

    # ── Rule Bonuses ───────────────────────────────────────────
    rule_blacklisted_merchant: int = Field(default=30, alias="RULE_BLACKLISTED_MERCHANT")
    rule_new_device: int = Field(default=10, alias="RULE_NEW_DEVICE")
    rule_high_amount_ratio: int = Field(default=20, alias="RULE_HIGH_AMOUNT_RATIO")
    rule_late_night: int = Field(default=10, alias="RULE_LATE_NIGHT")
    rule_location_changed: int = Field(default=10, alias="RULE_LOCATION_CHANGED")
    rule_long_confirmation_delay: int = Field(default=15, alias="RULE_LONG_CONFIRMATION_DELAY")
    rule_multiple_amount_edits: int = Field(default=15, alias="RULE_MULTIPLE_AMOUNT_EDITS")
    rule_repeated_back_navigation: int = Field(default=10, alias="RULE_REPEATED_BACK_NAVIGATION")
    rule_warning_dismissed: int = Field(default=20, alias="RULE_WARNING_DISMISSED")
    rule_interaction_anomaly: int = Field(default=15, alias="RULE_INTERACTION_ANOMALY")
    rule_receiver_not_in_contacts: int = Field(default=8, alias="RULE_RECEIVER_NOT_IN_CONTACTS")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "populate_by_name": True,
    }


# Singleton settings instance
settings = Settings()
