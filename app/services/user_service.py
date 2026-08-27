"""
FIGMENT Services — User Service.
Provides profile lookup and user risk management.
"""

from typing import Optional
from app.schemas.user import UserProfile
from app.database.repositories import UserRepository
from app.utils.logger import get_logger

logger = get_logger(__name__)


class UserService:
    """User service for profile lookups and management."""

    def __init__(self, user_repo: UserRepository):
        self.user_repo = user_repo

    async def get_user_profile(self, user_id: str) -> UserProfile:
        """Fetch user profile or return default if not found."""
        profile = await self.user_repo.get_user(user_id)
        if profile is None:
            profile = UserProfile(user_id=user_id)
        return profile

    async def save_user_profile(self, profile: UserProfile) -> str:
        """Create or update user profile."""
        return await self.user_repo.save_user(profile)
