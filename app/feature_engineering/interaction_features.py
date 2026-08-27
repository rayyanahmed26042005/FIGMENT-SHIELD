"""
FIGMENT Feature Engineering — Pre-Confirmation Interaction Features.
Analyzes only approved pre-confirmation telemetry. Derived signals are useful for
rules and explanations, but are deliberately excluded from the model vector.
"""

from typing import Dict, Any, Optional
from app.schemas.transaction import InteractionInfo


def extract_interaction_features(
    interaction: Optional[InteractionInfo] = None,
    baseline: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Extract raw and derived behavioral interaction features.

    The nine raw fields match the v1.2 behavior-model contract exactly.

    Args:
        interaction: InteractionInfo schema or None (uses default baseline).

    Returns:
        Dictionary of raw and derived interaction features.
    """
    if interaction is None:
        interaction = InteractionInfo()

    baseline = baseline or {}
    dwell_ms = float(getattr(interaction, "confirmation_dwell_time_ms", 2500.0) or 2500.0)
    amount_entry_ms = float(getattr(interaction, "amount_entry_duration_ms", 2000.0) or 2000.0)
    largest_pause_ms = float(getattr(interaction, "largest_pause_during_amount_entry_ms", 500.0) or 500.0)
    amt_edits = int(getattr(interaction, "amount_edit_count", 0) or 0)
    rec_changes = int(getattr(interaction, "recipient_change_count", 0) or 0)
    back_navs = int(getattr(interaction, "back_navigation_count", 0) or 0)
    retries = int(getattr(interaction, "retry_attempt_count", 0) or 0)
    warning_dismissed = bool(getattr(interaction, "warning_dismissed", False) or False)
    verified = bool(getattr(interaction, "recipient_verified_before_payment", False))
    avg_dwell = float(baseline.get("avg_confirmation_time_ms", 30_000.0) or 30_000.0)
    avg_entry = float(baseline.get("avg_amount_entry_time_ms", 2000.0) or 2000.0)
    dwell_ratio = dwell_ms / max(avg_dwell, 1.0)
    entry_ratio = amount_entry_ms / max(avg_entry, 1.0)
    hesitation_score = round(min(100.0, max(0.0, (max(dwell_ratio, entry_ratio) - 1.0) * 25.0 + largest_pause_ms / 250.0)), 2)
    navigation_uncertainty = round(min(100.0, back_navs * 30.0 + retries * 20.0), 2)
    edit_ratio = round((amt_edits + rec_changes) / max(1, amt_edits + 1), 2)
    recipient_uncertainty = round(min(100.0, rec_changes * 35.0 + (25.0 if not verified else 0.0) + (25.0 if warning_dismissed else 0.0)), 2)
    interaction_anomaly_score = round(min(100.0, hesitation_score * 0.35 + navigation_uncertainty * 0.25 + recipient_uncertainty * 0.25 + min(100.0, amt_edits * 25.0) * 0.15), 2)

    return {
        "confirmation_dwell_time_ms": dwell_ms,
        "amount_entry_duration_ms": amount_entry_ms,
        "largest_pause_during_amount_entry_ms": largest_pause_ms,
        "amount_edit_count": amt_edits,
        "recipient_change_count": rec_changes,
        "back_navigation_count": back_navs,
        "retry_attempt_count": retries,
        "warning_dismissed": warning_dismissed,
        "recipient_verified_before_payment": verified,
        "hesitation_score": hesitation_score,
        "interaction_anomaly_score": interaction_anomaly_score,
        "navigation_uncertainty": navigation_uncertainty,
        "edit_ratio": edit_ratio,
        "recipient_uncertainty": recipient_uncertainty,
    }
