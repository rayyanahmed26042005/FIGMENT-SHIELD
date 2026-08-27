"""
FIGMENT — Biometric Agent Training Pipeline.
Trains a lightweight Random Forest classifier on keystroke and touch dynamics.
Saves:
  - app/models/biometric_model.joblib
  - app/models/biometric_scaler.joblib
  - app/models/metadata.json (updated)
"""

import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    confusion_matrix,
    classification_report,
)

from training.utils import (
    load_dataset,
    get_model_path,
    save_metadata,
)

BIOMETRIC_FEATURES = [
    "typing_speed_ms",
    "hold_time_ms",
    "flight_time_ms",
    "touch_pressure",
    "touch_size",
]


def train_biometric_agent(test_size: float = 0.25, random_state: int = 42):
    print("=" * 60)
    print("FIGMENT — Training Biometric Agent (StandardScaler + Random Forest)")
    print("=" * 60)

    # 1. Load Dataset
    df = load_dataset("biometric_dataset.csv")
    print(f"Loaded {len(df)} biometric profiles from biometric_dataset.csv")

    # 2. Preprocess & Target Encoding (1 = IMPOSTER / Fraud, 0 = GENUINE)
    df["target"] = (df["label"].str.upper() == "IMPOSTER").astype(int)

    X = df[BIOMETRIC_FEATURES].values
    y = df["target"].values

    # 3. Train/Test Split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y
    )
    print(f"Training samples: {len(X_train)} | Test samples: {len(X_test)}")

    # 4. Feature Scaling
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    # 5. Model Training (Random Forest)
    model = RandomForestClassifier(
        n_estimators=50,
        max_depth=6,
        class_weight="balanced",
        random_state=random_state,
        n_jobs=-1,
    )
    model.fit(X_train_scaled, y_train)

    # 6. Evaluation
    y_pred = model.predict(X_test_scaled)
    y_prob = model.predict_proba(X_test_scaled)[:, 1]

    acc = float(accuracy_score(y_test, y_pred))
    prec = float(precision_score(y_test, y_pred, zero_division=0))
    rec = float(recall_score(y_test, y_pred, zero_division=0))
    f1 = float(f1_score(y_test, y_pred, zero_division=0))
    roc_auc = float(roc_auc_score(y_test, y_prob))
    cm = confusion_matrix(y_test, y_pred).tolist()

    print("\n--- Evaluation Metrics ---")
    print(f"Accuracy:  {acc:.4f}")
    print(f"Precision: {prec:.4f}")
    print(f"Recall:    {rec:.4f}")
    print(f"F1-Score:  {f1:.4f}")
    print(f"ROC AUC:   {roc_auc:.4f}")
    print("\nConfusion Matrix:")
    print(np.array(cm))
    print("\nClassification Report:\n", classification_report(y_test, y_pred, target_names=["GENUINE", "IMPOSTER"]))

    # 7. Save Artifacts
    model_path = get_model_path("biometric_model.joblib")
    scaler_path = get_model_path("biometric_scaler.joblib")

    joblib.dump(model, model_path)
    joblib.dump(scaler, scaler_path)
    print(f"\nSaved model to:  {model_path}")
    print(f"Saved scaler to: {scaler_path}")

    # 8. Save Metadata
    save_metadata({
        "biometric": {
            "model_file": "biometric_model.joblib",
            "scaler_file": "biometric_scaler.joblib",
            "algorithm": "StandardScaler + Random Forest Classifier",
            "version": "1.0.0",
            "classes": ["GENUINE", "IMPOSTER"],
            "features": BIOMETRIC_FEATURES,
            "metrics": {
                "accuracy": round(acc, 4),
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
                "roc_auc": round(roc_auc, 4),
                "confusion_matrix": cm,
            },
        }
    })
    print("Updated app/models/metadata.json with Biometric Agent metadata.")
    return {
        "accuracy": acc,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "roc_auc": roc_auc,
        "confusion_matrix": cm,
    }


if __name__ == "__main__":
    train_biometric_agent()
