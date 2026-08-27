"""
FIGMENT Services — Simulation Service.
Generates realistic sample UPI transactions representing normal and fraudulent scenarios:
  1. normal_payment
  2. kyc_scam
  3. cashback_qr
  4. refund_scam
  5. blacklisted_merchant
  6. typing_mismatch
  7. high_amount_unknown_merchant
"""

import random
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

from app.schemas.transaction import (
    TransactionRequest,
    DeviceInfo,
    NetworkInfo,
    LocationInfo,
)
from app.schemas.response import SimulationResponse, FraudAnalysisResponse
from app.services.transaction_service import TransactionService
from app.utils.constants import INDIAN_CITIES
from app.utils.logger import get_logger

logger = get_logger(__name__)

SCENARIO_LIST = [
    "normal_payment",
    "kyc_scam",
    "cashback_qr",
    "refund_scam",
    "blacklisted_merchant",
    "typing_mismatch",
    "high_amount_unknown_merchant",
]


class SimulationService:
    """Traffic and fraud scenario simulation service."""

    def __init__(self, transaction_service: TransactionService):
        self.transaction_service = transaction_service

    async def run_simulation(
        self, count: int = 10, scenario: Optional[str] = None
    ) -> SimulationResponse:
        """
        Generate and analyze simulated transactions.
        If `scenario` is given, uses that scenario exclusively; otherwise round-robins.
        """
        transactions: List[TransactionRequest] = []
        for i in range(count):
            sc = scenario if scenario and scenario in SCENARIO_LIST else SCENARIO_LIST[i % len(SCENARIO_LIST)]
            tx = self._generate_transaction_for_scenario(sc, idx=i)
            transactions.append(tx)

        # Process each transaction
        results: List[FraudAnalysisResponse] = []
        for tx in transactions:
            res = await self.transaction_service.analyze_transaction(tx)
            results.append(res)

        decisions_count = {"ALLOW": 0, "CHALLENGE": 0, "BLOCK": 0}
        total_latency = 0.0

        for r in results:
            decisions_count[r.decision.value] += 1
            total_latency += r.latency_ms

        summary = {
            "total_simulated": len(results),
            "scenarios_used": [scenario] if scenario else SCENARIO_LIST,
            "decisions": decisions_count,
            "avg_latency_ms": round(total_latency / len(results), 2) if results else 0.0,
        }

        return SimulationResponse(
            count=len(results),
            results=results,
            summary=summary,
        )

    def _generate_transaction_for_scenario(
        self, scenario: str, idx: int
    ) -> TransactionRequest:
        tx_id = f"TXN_SIM_{uuid.uuid4().hex[:8].upper()}"
        user_id = f"USR{1000 + (idx % 50):04d}"
        city_info = INDIAN_CITIES[idx % len(INDIAN_CITIES)]

        if scenario == "normal_payment":
            return TransactionRequest(
                transaction_id=tx_id,
                user_id=user_id,
                sender_vpa=f"user{idx}@oksbi",
                receiver_vpa="swiggy@okaxis",
                merchant_name="Swiggy",
                merchant_category="FOOD_DELIVERY",
                amount=round(random.uniform(150, 480), 2),
                currency="INR",
                payment_mode="UPI_INTENT",
                timestamp=datetime.now(timezone.utc),
                bank="SBI",
                device=DeviceInfo(
                    device_id="DEV001",
                    device_model="Samsung Galaxy S23",
                    os="Android 14",
                    app_version="1.0.0",
                ),
                network=NetworkInfo(
                    ip_hash="IP_HASH_001", network_type="WIFI", carrier="Jio"
                ),
                location=LocationInfo(
                    city=city_info["city"],
                    state=city_info["state"],
                    lat=city_info["lat"],
                    lon=city_info["lon"],
                ),
                message="Dinner order payment",
            )

        elif scenario == "kyc_scam":
            return TransactionRequest(
                transaction_id=tx_id,
                user_id=user_id,
                sender_vpa=f"user{idx}@oksbi",
                receiver_vpa="scam_kyc@upi",
                merchant_name="Fake KYC Verification Portal",
                merchant_category="UNKNOWN",
                amount=9999.00,
                currency="INR",
                payment_mode="UPI_COLLECT",
                timestamp=datetime.now(timezone.utc).replace(hour=2),
                bank="SBI",
                device=DeviceInfo(
                    device_id="DEV_SCAM_099",
                    device_model="Unknown Device",
                    os="Android 11",
                    app_version="1.0.0",
                ),
                network=NetworkInfo(
                    ip_hash="IP_HASH_UNKNOWN", network_type="MOBILE", carrier="Vi"
                ),
                location=LocationInfo(
                    city="Delhi", state="Delhi", lat=28.704, lon=77.102
                ),
                message="URGENT: Your SBI account is blocked! Complete KYC verification immediately at http://sbi-kyc-update.com or pay fee",
            )

        elif scenario == "cashback_qr":
            return TransactionRequest(
                transaction_id=tx_id,
                user_id=user_id,
                sender_vpa=f"user{idx}@okhdfc",
                receiver_vpa="lottery_win@upi",
                merchant_name="Lucky Winner Prize Hub",
                merchant_category="UNKNOWN",
                amount=2499.00,
                currency="INR",
                payment_mode="UPI_QR",
                timestamp=datetime.now(timezone.utc),
                bank="HDFC",
                device=DeviceInfo(
                    device_id="DEV002",
                    device_model="Redmi Note 12",
                    os="Android 13",
                    app_version="1.0.0",
                ),
                network=NetworkInfo(
                    ip_hash="IP_HASH_002", network_type="MOBILE", carrier="Airtel"
                ),
                location=LocationInfo(
                    city=city_info["city"],
                    state=city_info["state"],
                    lat=city_info["lat"],
                    lon=city_info["lon"],
                ),
                message="Congratulations! Scan QR to claim Rs 50000 cashback reward prize immediately",
            )

        elif scenario == "refund_scam":
            return TransactionRequest(
                transaction_id=tx_id,
                user_id=user_id,
                sender_vpa=f"user{idx}@okaxis",
                receiver_vpa="refund_desk@upi",
                merchant_name="Official Refund Processing Desk",
                merchant_category="UNKNOWN",
                amount=1500.00,
                currency="INR",
                payment_mode="UPI_COLLECT",
                timestamp=datetime.now(timezone.utc),
                bank="AXIS",
                device=DeviceInfo(
                    device_id="DEV_UNKNOWN_98",
                    device_model="OnePlus 9",
                    os="Android 12",
                    app_version="1.0.0",
                ),
                network=NetworkInfo(
                    ip_hash="IP_HASH_003", network_type="WIFI", carrier="Airtel"
                ),
                location=LocationInfo(
                    city=city_info["city"],
                    state=city_info["state"],
                    lat=city_info["lat"],
                    lon=city_info["lon"],
                ),
                message="Electricity bill overpayment refund approval code. Verify immediately to claim refund.",
            )

        elif scenario == "blacklisted_merchant":
            return TransactionRequest(
                transaction_id=tx_id,
                user_id=user_id,
                sender_vpa=f"user{idx}@oksbi",
                receiver_vpa="BLK001",
                merchant_name="FraudMerchant1",
                merchant_category="SCAM",
                amount=1800.00,
                currency="INR",
                payment_mode="UPI_INTENT",
                timestamp=datetime.now(timezone.utc),
                bank="SBI",
                device=DeviceInfo(
                    device_id="DEV003",
                    device_model="Realme GT",
                    os="Android 14",
                    app_version="1.0.0",
                ),
                network=NetworkInfo(
                    ip_hash="IP_HASH_004", network_type="WIFI", carrier="Jio"
                ),
                location=LocationInfo(
                    city=city_info["city"],
                    state=city_info["state"],
                    lat=city_info["lat"],
                    lon=city_info["lon"],
                ),
                message="Payment to Merchant BLK001",
            )

        elif scenario == "typing_mismatch":
            return TransactionRequest(
                transaction_id=tx_id,
                user_id=user_id,
                sender_vpa=f"user{idx}@okaxis",
                receiver_vpa="zomato@okhdfc",
                merchant_name="Zomato",
                merchant_category="FOOD_DELIVERY",
                amount=350.00,
                currency="INR",
                payment_mode="UPI_INTENT",
                timestamp=datetime.now(timezone.utc),
                bank="AXIS",
                device=DeviceInfo(
                    device_id="DEV_BORROWED",
                    device_model="Vivo V29",
                    os="Android 14",
                    app_version="1.0.0",
                ),
                network=NetworkInfo(
                    ip_hash="IP_HASH_05", network_type="WIFI", carrier="Airtel"
                ),
                location=LocationInfo(
                    city=city_info["city"],
                    state=city_info["state"],
                    lat=city_info["lat"],
                    lon=city_info["lon"],
                ),
                message="Late lunch payment",
            )

        else:  # high_amount_unknown_merchant
            return TransactionRequest(
                transaction_id=tx_id,
                user_id=user_id,
                sender_vpa=f"user{idx}@okhdfc",
                receiver_vpa="unknown_luxury_hub@okaxis",
                merchant_name="Global Diamond Trade Hub",
                merchant_category="ELECTRONICS",
                amount=75000.00,
                currency="INR",
                payment_mode="UPI_INTENT",
                timestamp=datetime.now(timezone.utc).replace(hour=3),
                bank="HDFC",
                device=DeviceInfo(
                    device_id="DEV_NEW_UNREGISTERED",
                    device_model="iPhone 15 Pro",
                    os="iOS 17.4",
                    app_version="1.0.0",
                ),
                network=NetworkInfo(
                    ip_hash="IP_HASH_FOREIGN", network_type="MOBILE", carrier="Vi"
                ),
                location=LocationInfo(
                    city="Kolkata", state="West Bengal", lat=22.572, lon=88.363
                ),
                message="High value transaction export purchase",
            )
