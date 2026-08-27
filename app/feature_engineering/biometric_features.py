"""
FIGMENT Feature Engineering — Biometric features (simulated).
In production, these would come from the UPI app's MotionEvent/keyboard sensors.
For now, generates realistic random values for simulation.
"""

import random
from typing import Dict, Any


def extract_biometric_features(
    user_id: str,
    device_id: str,
) -> Dict[str, Any]:
    """
    Generate simulated biometric features.

    In production, these would be captured by the UPI app:
    - Keystroke dynamics (typing speed, hold time, flight time)
    - Touch biometrics (pressure, size from Android MotionEvent)

    For simulation, we generate values based on the user_id hash
    to maintain consistency per user while adding realistic variance.

    Features:
        - typing_speed: milliseconds per key (avg 80–200ms)
        - hold_time: key hold duration in ms (avg 50–150ms)
        - flight_time: time between key releases and next press (avg 30–120ms)
        - touch_pressure: Android MotionEvent pressure (0.0–1.0)
        - touch_size: Android MotionEvent touch area (0.0–1.0)

    Args:
        user_id: User identifier for consistent simulation.
        device_id: Device identifier.

    Returns:
        Dictionary of biometric features.
    """
    # Use user_id hash as seed for consistent per-user baselines
    seed = hash(user_id) % (2**31)
    rng = random.Random(seed)

    # Generate user's baseline biometric profile
    base_typing_speed = rng.uniform(80, 200)
    base_hold_time = rng.uniform(50, 150)
    base_flight_time = rng.uniform(30, 120)
    base_pressure = rng.uniform(0.2, 0.8)
    base_size = rng.uniform(0.1, 0.6)

    # Add realistic variance for current session
    # (small deviation = same user, large deviation = different user)
    session_rng = random.Random()  # Truly random for session
    variance = session_rng.uniform(0.8, 1.2)  # Normal user stays within 20%

    typing_speed = base_typing_speed * variance
    hold_time = base_hold_time * session_rng.uniform(0.85, 1.15)
    flight_time = base_flight_time * session_rng.uniform(0.85, 1.15)
    touch_pressure = min(1.0, max(0.0, base_pressure * session_rng.uniform(0.9, 1.1)))
    touch_size = min(1.0, max(0.0, base_size * session_rng.uniform(0.9, 1.1)))

    return {
        "typing_speed": round(typing_speed, 2),
        "hold_time": round(hold_time, 2),
        "flight_time": round(flight_time, 2),
        "touch_pressure": round(touch_pressure, 4),
        "touch_size": round(touch_size, 4),
        "device_id": device_id,
    }
