"""
FIGMENT API — Transaction Endpoints.
Primary endpoint for real-time UPI fraud detection.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from app.schemas.transaction import TransactionRequest
from app.schemas.response import FraudAnalysisResponse
from app.services.transaction_service import TransactionService
from app.dependencies import get_transaction_service
from app.utils.logger import get_logger
from app.utils.metrics import collector as metrics_collector

logger = get_logger(__name__)
router = APIRouter()


@router.post(
    "/analyze",
    response_model=FraudAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Analyze UPI Transaction for Fraud",
    description="Main entry point for fraud evaluation. Runs feature extraction and 4 agents concurrently.",
)
async def analyze_transaction(
    transaction: TransactionRequest,
    service: TransactionService = Depends(get_transaction_service),
) -> FraudAnalysisResponse:
    """
    Analyze incoming transaction JSON and return real-time decision (ALLOW, CHALLENGE, BLOCK).
    """
    try:
        response = await service.analyze_transaction(transaction)
        return response
    except Exception as e:
        metrics_collector.record_error()
        logger.error(f"Error during transaction analysis: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Fraud analysis failed: {str(e)}",
        )


@router.get(
    "/transaction/{transaction_id}",
    summary="Get Transaction Decision History",
    description="Fetch stored fraud analysis record and decision explainability.",
)
async def get_transaction(
    transaction_id: str,
    service: TransactionService = Depends(get_transaction_service),
):
    """Retrieve decision log for a past transaction."""
    log = await service.transaction_repo.get_transaction(transaction_id)
    if not log:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transaction '{transaction_id}' not found",
        )
    return log
