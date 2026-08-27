"""
FIGMENT Schemas — User profile model.
"""

from pydantic import BaseModel, Field
from typing import List, Optional


class UserProfile(BaseModel):
    """
    User profile stored in MongoDB.
    Contains behavioral baselines for anomaly detection.
    """
    user_id: str = Field(..., description="Unique user identifier")
    name: str = Field(default="Unknown User", description="Display name")
    bank: str = Field(default="Unknown", description="Primary bank")
    home_city: str = Field(default="Unknown", description="Home city for location comparison")
    home_state: str = Field(default="Unknown", description="Home state")
    home_lat: Optional[float] = Field(default=None, description="Home latitude")
    home_lon: Optional[float] = Field(default=None, description="Home longitude")
    known_devices: List[str] = Field(default_factory=list, description="Known device hashes")
    average_amount: float = Field(default=500.0, description="30-day average transaction amount")
    total_transactions: int = Field(default=0, description="Total historical transactions")
    favorite_merchants: List[str] = Field(
        default_factory=list, description="Frequently used merchant names"
    )
    favorite_receivers: List[str] = Field(
        default_factory=list, description="Frequently paid VPAs"
    )
    risk_level: str = Field(default="LOW", description="User risk level: LOW, MEDIUM, HIGH")
    last_city: Optional[str] = Field(default=None, description="City of last transaction")
    last_device: Optional[str] = Field(default=None, description="Device of last transaction")
    last_network_type: Optional[str] = Field(default=None, description="Network type of last transaction")
