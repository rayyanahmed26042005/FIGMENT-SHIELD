"""
FIGMENT Feature Engineering — Behavioral features (time, history, anomaly signals).
Uses user profile, transaction history, and cache for real-time behavioral analysis.
"""

import math
from datetime import datetime
from typing import Dict, Any, Optional

from app.schemas.transaction import TransactionRequest
from app.schemas.user import UserProfile
from app.feature_engineering.interaction_features import extract_interaction_features
from app.utils.hashing import hash_device_id, hash_merchant_id, hash_receiver_id
from app.utils.constants import (
    MERCHANT_CATEGORIES,
    LATE_NIGHT_START,
    LATE_NIGHT_END,
    HIGH_AMOUNT_RATIO,
)


def extract_behavioral_features(
    transaction: TransactionRequest,
    user_profile: Optional[UserProfile] = None,
    cache_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Extract behavioral features from the transaction, user context, and interaction telemetry.

    Features extracted:
        - amount: transaction amount
        - hour_of_day: 0–23
        - day_of_week: 0 (Mon) – 6 (Sun)
        - is_late_night: boolean
        - merchant_seen_before: user has transacted with this merchant
        - receiver_seen_before: receiver VPA is known
        - transaction_count_1h: transactions in last hour
        - transaction_count_24h: transactions in last 24 hours
        - average_amount_30d: user's 30-day average spend
        - amount_ratio: current amount / average amount
        - amount_is_high: amount_ratio > HIGH_AMOUNT_RATIO
        - new_device: device not in user's known devices
        - location_changed: city differs from last transaction
        - distance_from_last_city: Haversine distance in km
        - network_changed: network type changed from last transaction
        - merchant_category_encoded: integer encoding of merchant category
        - network_type, merchant_category, payment_mode
        - Pre-confirmation interaction features & derived metrics (hesitation, uncertainty, edits)

    Args:
        transaction: The incoming transaction.
        user_profile: User profile from MongoDB (or None for new users).
        cache_data: Recent cache data from Redis (or empty dict).

    Returns:
        Dictionary of behavioral and interaction features.
    """
    if cache_data is None:
        cache_data = {}

    if user_profile is None:
        user_profile = UserProfile(user_id=transaction.user_id)

    # ── Time features ──────────────────────────────────────────
    ts = transaction.timestamp
    hour = ts.hour
    day_of_week = ts.weekday()
    is_late_night = hour >= LATE_NIGHT_START or hour < LATE_NIGHT_END

    # ── Amount features ────────────────────────────────────────
    amount = transaction.amount
    # The demo starts with a deliberately realistic baseline instead of the
    # old arbitrary ₹500/2.5s defaults. A learned baseline still takes
    # precedence as soon as allowed payments exist.
    avg_amount = float(cache_data.get("avg_transaction_amount") or 300.0)
    amount_ratio = amount / avg_amount if avg_amount > 0 else 1.0
    amount_is_high = amount_ratio > HIGH_AMOUNT_RATIO

    # ── Merchant / receiver history ────────────────────────────
    trusted_merchants = cache_data.get("trusted_merchants", user_profile.favorite_merchants)
    trusted_receivers = cache_data.get("trusted_receivers", user_profile.favorite_receivers)
    trusted_devices = cache_data.get("trusted_devices", user_profile.known_devices)
    trusted_locations = cache_data.get("trusted_locations", [user_profile.last_city, user_profile.home_city])
    merchant_seen = (
        hash_merchant_id(transaction.merchant_name) in trusted_merchants
        if cache_data.get("trusted_merchants") is not None
        else transaction.merchant_name in trusted_merchants
    )
    receiver_seen = (
        hash_receiver_id(transaction.receiver_vpa) in trusted_receivers
        if cache_data.get("trusted_receivers") is not None
        else transaction.receiver_vpa in trusted_receivers
    )

    # ── Transaction frequency (from cache) ─────────────────────
    tx_count_1h = cache_data.get("transaction_count_1h", 0)
    tx_count_24h = cache_data.get("transaction_count_24h", 0)

    # Device and location changes are intentionally out of scope for the
    # hackathon demo. They require stronger identity/location guarantees than
    # the mobile client provides, and previously caused false positives.
    new_device = False
    location_changed = False

    # Calculate Haversine distance
    distance_km = 0.0
    if location_changed and transaction.location.lat and transaction.location.lon:
        home_lat = user_profile.home_lat
        home_lon = user_profile.home_lon
        if home_lat and home_lon:
            distance_km = _haversine(
                home_lat, home_lon,
                transaction.location.lat, transaction.location.lon,
            )

    # ── Network change ─────────────────────────────────────────
    last_network = user_profile.last_network_type or "UNKNOWN"
    current_network = transaction.network.network_type
    network_changed = (
        last_network != "UNKNOWN"
        and current_network != "UNKNOWN"
        and last_network != current_network
    )

    # ── Merchant category encoding ─────────────────────────────
    category_encoded = MERCHANT_CATEGORIES.get(
        transaction.merchant_category, MERCHANT_CATEGORIES["UNKNOWN"]
    )

    # ── Pre-confirmation Interaction Telemetry & Derived Features ──
    interaction_features = extract_interaction_features(
        getattr(transaction, "interaction", None), baseline=cache_data
    )

    behavioral_dict = {
        "amount": amount,
        "hour_of_day": hour,
        "day_of_week": day_of_week,
        "is_late_night": is_late_night,
        "merchant_seen_before": merchant_seen,
        "receiver_seen_before": receiver_seen,
        "transaction_count_1h": tx_count_1h,
        "transaction_count_24h": tx_count_24h,
        "average_amount_30d": avg_amount,
        "amount_ratio": round(amount_ratio, 2),
        "amount_is_high": amount_is_high,
        "new_device": new_device,
        "location_changed": location_changed,
        "distance_from_last_city": round(distance_km, 2),
        "network_changed": network_changed,
        "merchant_category_encoded": category_encoded,
        "network_type": transaction.network.network_type,
        "merchant_category": transaction.merchant_category,
        "payment_mode": transaction.payment_mode,
        "avg_confirmation_time_ms": float(cache_data.get("avg_confirmation_time_ms") or 30_000.0),
    }

    behavioral_dict.update(interaction_features)
    return behavioral_dict


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Calculate the great-circle distance between two points on Earth
    using the Haversine formula.

    Args:
        lat1, lon1: Coordinates of point 1 (degrees).
        lat2, lon2: Coordinates of point 2 (degrees).

    Returns:
        Distance in kilometers.
    """
    R = 6371.0  # Earth radius in km

    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)

    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(d_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c
