"""Confirmed-fraud feedback endpoint. Feedback is stored, never retrained online."""

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, status

from app.dependencies import get_transaction_service
from app.schemas.fraud import FraudReportRequest

router = APIRouter()


@router.post("/report-fraud", status_code=status.HTTP_202_ACCEPTED, summary="Report confirmed fraud")
async def report_fraud(report: FraudReportRequest, service=Depends(get_transaction_service)):
    """Queue confirmed fraud evidence for an offline review/retraining process."""
    report_id = await service.transaction_repo.save_fraud_report({
        "transaction_id": report.transaction_id,
        "fraud_scenario": report.fraud_scenario,
        "user_confirmed": report.user_confirmed,
        "interaction": report.interaction.model_dump(),
        "timestamp": datetime.now(timezone.utc),
    })
    return {"status": "accepted", "report_id": report_id, "retraining_started": False}
