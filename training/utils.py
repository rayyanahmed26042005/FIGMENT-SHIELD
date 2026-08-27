"""
FIGMENT ML Training & Dataset Utilities.
Centralized helpers for text preprocessing, dataset loading, and metrics evaluation.
"""

import os
import re
import json
from typing import Dict, Any, Optional
import pandas as pd
import numpy as np

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET_DIRS = [
    os.path.join(BASE_DIR, "datasets"),
    os.path.join(BASE_DIR, "dataset"),
]
MODELS_DIR = os.path.join(BASE_DIR, "app", "models")


def get_dataset_path(filename: str) -> str:
    """Find dataset file in datasets/ or dataset/ directory."""
    for d in DATASET_DIRS:
        path = os.path.join(d, filename)
        if os.path.exists(path):
            return path
    raise FileNotFoundError(f"Dataset '{filename}' not found in {[d for d in DATASET_DIRS]}")


def load_dataset(filename: str) -> pd.DataFrame:
    """Load a CSV dataset into pandas DataFrame."""
    path = get_dataset_path(filename)
    return pd.read_csv(path)


def clean_text_for_pattern(text: str) -> str:
    """
    Clean and normalize message text for Pattern Agent training & inference:
    1. Lowercase
    2. Normalize URLs to 'url_token'
    3. Normalize phone numbers to 'phone_token'
    4. Normalize UPI handles to 'upi_token'
    5. Preserve banking and scam keywords (kyc, verify, sbi, otp, cashback, reward, refund, etc.)
    6. Strip excessive whitespace and punctuation
    """
    if not isinstance(text, str):
        return ""

    t = text.lower()
    # Normalize URLs
    t = re.sub(r'https?://\S+|www\.\S+|[a-zA-Z0-9-]+\.(?:com|in|org|net|io|co\.in)/\S*', ' url_token ', t)
    # Normalize UPI VPAs
    t = re.sub(r'[a-zA-Z0-9._-]+@[a-zA-Z]+', ' upi_token ', t)
    # Normalize phone numbers
    t = re.sub(r'\b(?:\+91[\s-]?)?[6-9]\d{9}\b', ' phone_token ', t)
    # Normalize amounts like Rs.500 or INR 500
    t = re.sub(r'(?:rs\.?|inr|₹)\s*\d+(?:\.\d+)?', ' amount_token ', t)
    # Remove special characters but keep words
    t = re.sub(r'[^a-z0-9_\s]', ' ', t)
    # Collapse multiple whitespaces
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def ensure_models_dir() -> str:
    """Ensure app/models directory exists and return its path."""
    os.makedirs(MODELS_DIR, exist_ok=True)
    return MODELS_DIR


def save_metadata(metadata_update: Dict[str, Any]):
    """Update or initialize app/models/metadata.json."""
    ensure_models_dir()
    meta_path = os.path.join(MODELS_DIR, "metadata.json")
    meta = {
        "version": "1.0.0",
        "description": "FIGMENT Production ML Model Registry",
        "updated_at": pd.Timestamp.now().isoformat(),
        "models": {}
    }
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            pass

    if "models" not in meta:
        meta["models"] = {}

    meta["models"].update(metadata_update)
    meta["updated_at"] = pd.Timestamp.now().isoformat()

    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)


def get_model_path(filename: str) -> str:
    """Return absolute path for a model artifact inside app/models/."""
    ensure_models_dir()
    return os.path.join(MODELS_DIR, filename)
