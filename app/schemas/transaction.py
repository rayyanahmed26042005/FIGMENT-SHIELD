"""
FIGMENT Schemas — Transaction request models.
Based on fields realistically accessible to a UPI app or bank backend.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime


class DeviceInfo(BaseModel):
    """Device information from the UPI app."""
    device_id: str = Field(..., description="Hashed device identifier")
    device_model: str = Field(default="Unknown", description="Device model name")
    os: str = Field(default="Unknown", description="Operating system and version")
    app_version: str = Field(default="1.0.0", description="UPI app version")


class NetworkInfo(BaseModel):
    """Network information from the transaction."""
    ip_hash: str = Field(default="", description="Hashed IP address")
    network_type: str = Field(default="UNKNOWN", description="WIFI, MOBILE, or UNKNOWN")
    carrier: str = Field(default="Unknown", description="Network carrier name")


class LocationInfo(BaseModel):
    """Location information — city-level only, no raw GPS."""
    city: str = Field(default="Unknown", description="City name")
    state: str = Field(default="Unknown", description="State name")
    lat: Optional[float] = Field(default=None, description="Latitude (city center)")
    lon: Optional[float] = Field(default=None, description="Longitude (city center)")


class InteractionInfo(BaseModel):
    """Pre-confirmation interaction metadata from the UPI app."""
    confirmation_dwell_time_ms: float = Field(
        default=2500.0, description="Dwell time on confirmation screen before action (ms)"
    )
    amount_entry_duration_ms: float = Field(
        default=2000.0, description="Time spent entering the payment amount (ms)"
    )
    largest_pause_during_amount_entry_ms: float = Field(
        default=500.0, description="Longest pause while entering the amount (ms)"
    )
    amount_edit_count: int = Field(
        default=0, description="Number of times the amount field was edited"
    )
    recipient_change_count: int = Field(
        default=0, description="Number of times the recipient was changed"
    )
    back_navigation_count: int = Field(
        default=0, description="Number of times the user pressed back before confirming"
    )
    retry_attempt_count: int = Field(
        default=0, description="Number of retry attempts before confirmation"
    )
    warning_dismissed: bool = Field(
        default=False, description="Whether safety warning or prompt was dismissed"
    )
    recipient_verified_before_payment: bool = Field(
        default=False, description="Whether the recipient was verified before payment"
    )

    @field_validator(
        "confirmation_dwell_time_ms", "amount_entry_duration_ms",
        "largest_pause_during_amount_entry_ms", mode="before"
    )
    @classmethod
    def normalize_timing(cls, value):
        """Accept numeric input and clamp malformed negative telemetry to zero."""
        try:
            return max(0.0, float(value))
        except (TypeError, ValueError):
            return 0.0

    @field_validator(
        "amount_edit_count", "recipient_change_count", "back_navigation_count",
        "retry_attempt_count", mode="before"
    )
    @classmethod
    def normalize_count(cls, value):
        """Coerce count telemetry to a non-negative integer."""
        try:
            return max(0, int(float(value)))
        except (TypeError, ValueError):
            return 0

    @field_validator("warning_dismissed", "recipient_verified_before_payment", mode="before")
    @classmethod
    def normalize_boolean(cls, value):
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes", "y"}
        return bool(value)


class TransactionRequest(BaseModel):
    """
    Complete incoming transaction schema.
    Every field here is realistically accessible to a UPI middleware.
    """
    transaction_id: str = Field(..., description="Unique transaction identifier")
    user_id: str = Field(..., description="Sender user identifier")
    sender_vpa: str = Field(..., description="Sender VPA (e.g., user@oksbi)")
    receiver_vpa: str = Field(..., description="Receiver VPA (e.g., merchant@okaxis)")
    merchant_name: str = Field(default="Unknown", description="Merchant display name")
    merchant_category: str = Field(default="UNKNOWN", description="Merchant category code")
    amount: float = Field(..., gt=0, description="Transaction amount in INR")
    currency: str = Field(default="INR", description="Currency code")
    payment_mode: str = Field(default="UPI_INTENT", description="UPI payment mode")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Transaction timestamp (UTC)")
    bank: str = Field(default="Unknown", description="Sender's bank")
    device: DeviceInfo = Field(default_factory=lambda: DeviceInfo(device_id="unknown"))
    network: NetworkInfo = Field(default_factory=NetworkInfo)
    location: LocationInfo = Field(default_factory=LocationInfo)
    interaction: Optional[InteractionInfo] = Field(
        default_factory=InteractionInfo, description="Pre-confirmation interaction metadata"
    )
    receiver_in_contacts: Optional[bool] = Field(
        default=None,
        description=(
            "Optional client hint: whether the receiver is in the payer's saved "
            "contacts. When omitted, FIGMENT infers it from contact_history. "
            "Used for explainability and rule scoring only — never as a model feature."
        ),
    )
    receiver_phone: Optional[str] = Field(
        default=None,
        description=(
            "Optional receiver phone number. Hashed before any cache write; "
            "retained in raw form only inside transaction history."
        ),
    )
    message: str = Field(default="", description="Transaction message/note")

    @field_validator("receiver_in_contacts", mode="before")
    @classmethod
    def normalize_contact_hint(cls, value):
        """Accept booleans, 0/1 and the usual string spellings; None stays None."""
        if value is None or isinstance(value, bool):
            return value
        if isinstance(value, str):
            text = value.strip().lower()
            if text in {"", "null", "none", "unknown"}:
                return None
            return text in {"true", "1", "yes", "y"}
        return bool(value)

    @field_validator("interaction", mode="before")
    @classmethod
    def default_missing_interaction(cls, value):
        return InteractionInfo() if value is None else value

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "transaction_id": "TXN1002345",
                    "user_id": "USR1023",
                    "sender_vpa": "rayyan@oksbi",
                    "receiver_vpa": "merchant@okaxis",
                    "merchant_name": "Swiggy Hyderabad",
                    "merchant_category": "FOOD_DELIVERY",
                    "amount": 249.50,
                    "currency": "INR",
                    "payment_mode": "UPI_INTENT",
                    "timestamp": "2026-08-21T14:31:55Z",
                    "bank": "SBI",
                    "device": {
                        "device_id": "hashed_device",
                        "device_model": "Samsung M35",
                        "os": "Android 15",
                        "app_version": "1.0.0",
                    },
                    "network": {
                        "ip_hash": "IP_HASH",
                        "network_type": "WIFI",
                        "carrier": "Jio",
                    },
                    "location": {
                        "city": "Hyderabad",
                        "state": "Telangana",
                        "lat": 17.385,
                        "lon": 78.486,
                    },
                    "interaction": {
                        "confirmation_dwell_time_ms": 2340.0,
                        "amount_entry_duration_ms": 1800.0,
                        "largest_pause_during_amount_entry_ms": 420.0,
                        "amount_edit_count": 0,
                        "recipient_change_count": 0,
                        "back_navigation_count": 0,
                        "retry_attempt_count": 0,
                        "warning_dismissed": False,
                        "recipient_verified_before_payment": True,
                    },
                    "message": "Paying Swiggy order #83921",
                    "receiver_in_contacts": True,
                }
            ]
        }
    }
