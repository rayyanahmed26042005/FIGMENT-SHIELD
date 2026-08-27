"""
FIGMENT API — Simulation & User Info Endpoints.
"""

from fastapi import APIRouter, Depends, Query, HTTPException, status
from app.schemas.response import SimulationResponse
from app.schemas.user import UserProfile
from app.services.simulation_service import SimulationService
from app.services.user_service import UserService
from app.dependencies import (
    get_simulation_service,
    get_user_service,
    get_neo4j,
)

router = APIRouter()


@router.post(
    "/simulate",
    response_model=SimulationResponse,
    summary="Generate & Analyze Simulated UPI Traffic",
    description="Generates sample transactions representing normal food orders, cashback scams, unknown merchants, and blacklisted merchants.",
)
async def simulate_transactions(
    count: int = Query(default=10, ge=1, le=1000, description="Number of transactions to simulate"),
    service: SimulationService = Depends(get_simulation_service),
) -> SimulationResponse:
    """Run traffic simulation and return analysis results."""
    return await service.run_simulation(count=count)


@router.get(
    "/user/{user_id}",
    response_model=UserProfile,
    summary="Get User Behavioral Profile",
    description="Fetch behavioral profile, home city, average spend, and known devices for a user.",
)
async def get_user_profile(
    user_id: str,
    service: UserService = Depends(get_user_service),
) -> UserProfile:
    """Retrieve user profile."""
    return await service.get_user_profile(user_id)


@router.get(
    "/network/{merchant_id}",
    summary="Get Merchant Graph Information",
    description="Fetch merchant risk score, blacklist status, and graph connections.",
)
async def get_merchant_network_info(
    merchant_id: str,
    neo4j=Depends(get_neo4j),
):
    """Retrieve merchant graph details."""
    info = await neo4j.get_merchant_risk(merchant_id)
    return {
        "merchant_id": merchant_id,
        "graph_info": info,
    }
