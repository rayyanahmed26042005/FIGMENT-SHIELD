"""Deterministically generate the v1.2 Behavior Agent training dataset.

This utility is intentionally not run during API startup or import. Run it manually
when a new synthetic dataset is required: ``python training/generate_behavior_dataset.py``.
"""

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


SCENARIOS = ("KYC Scam", "Cashback Scam", "QR Scam", "Refund Scam", "Customer Care Scam", "Loan Scam", "Investment Scam")


def generate_behavior_dataset(rows: int = 100_000, seed: int = 42) -> pd.DataFrame:
    """Return a deterministic personal-behaviour dataset for Isolation Forest.

    Legitimate users have an approximately ₹300 baseline but can naturally make
    payments up to about 4.5x that baseline. The confirmation flow is centered
    near 30 seconds. Fraud rows combine much larger amount outliers and strong
    hesitation/interaction changes; no device, location, contact, or message
    fields are part of this behavioural model.
    """
    if rows < 100:
        raise ValueError("rows must be at least 100")
    rng = np.random.default_rng(seed)
    fraud_count = round(rows * 0.03)
    is_fraud = np.zeros(rows, dtype=int)
    is_fraud[:fraud_count] = 1
    rng.shuffle(is_fraud)
    fraud = is_fraud.astype(bool)

    average_amount = rng.lognormal(np.log(300), 0.30, rows).clip(120, 1_200).round(2)
    normal_ratio = np.where(
        rng.random(rows) < 0.12,
        rng.uniform(2.0, 4.5, rows),  # a ₹1,000 payment against a ₹300 average is normal
        rng.lognormal(0.0, 0.42, rows),
    )
    normal_ratio = np.clip(normal_ratio, 0.08, 4.5)
    fraud_ratio = rng.lognormal(np.log(18), 0.65, rows).clip(6.0, 250.0)
    amount_ratio = np.where(fraud, fraud_ratio, normal_ratio)
    amount = (average_amount * amount_ratio).round(2)
    data = {
        "amount": amount,
        "average_amount_30d": average_amount,
        "amount_ratio": amount_ratio.round(2),
        "payment_mode": rng.choice(["UPI_INTENT", "UPI_COLLECT", "QR"], rows, p=[.55, .2, .25]),
        "confirmation_dwell_time_ms": np.where(fraud, rng.uniform(52_000, 100_000, rows), rng.normal(30_000, 5_000, rows).clip(16_000, 44_000)).round(1),
        "amount_entry_duration_ms": np.where(fraud, rng.uniform(16_000, 50_000, rows), rng.normal(6_000, 2_000, rows).clip(1_000, 14_000)).round(1),
        "largest_pause_during_amount_entry_ms": np.where(fraud, rng.uniform(5_000, 18_000, rows), rng.uniform(100, 2_500, rows)).round(1),
        "amount_edit_count": np.where(fraud, rng.integers(3, 8, rows), rng.choice([0, 1, 2], rows, p=[.68, .28, .04])),
        "recipient_change_count": np.where(fraud, rng.integers(2, 5, rows), rng.choice([0, 1], rows, p=[.96, .04])),
        "back_navigation_count": np.where(fraud, rng.choice([1, 2, 3], rows, p=[.25, .5, .25]), rng.choice([0, 1], rows, p=[.98, .02])),
        "retry_attempt_count": np.where(fraud, rng.choice([0, 1, 2], rows, p=[.3, .45, .25]), rng.choice([0, 1], rows, p=[.98, .02])),
        "is_fraud": is_fraud,
    }
    frame = pd.DataFrame(data)
    frame["fraud_scenario"] = np.where(fraud, rng.choice(SCENARIOS, rows), "Legitimate")
    return frame


def main() -> None:
    output = BASE_DIR / "datasets" / "behavior_agent_transactions.csv"
    generate_behavior_dataset().to_csv(output, index=False)
    print(f"Generated {output}")


if __name__ == "__main__":
    main()
