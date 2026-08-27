"""
FIGMENT — Behavior Agent Training Pipeline.
Trains an Isolation Forest anomaly detection model on UPI transaction features.
Saves:
  - app/models/behavior_model_v1_2.joblib
  - app/models/behavior_scaler.joblib
  - app/models/behavior_encoder.joblib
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
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    confusion_matrix,
    classification_report,
    average_precision_score,
)
from sklearn.model_selection import train_test_split

from training.utils import (
    load_dataset,
    get_model_path,
    save_metadata,
)

NUMERICAL_FEATURES = [
    "amount", "average_amount_30d", "amount_ratio",
    "confirmation_dwell_time_ms", "amount_entry_duration_ms",
    "largest_pause_during_amount_entry_ms", "amount_edit_count",
    "recipient_change_count", "back_navigation_count", "retry_attempt_count",
]

CATEGORICAL_FEATURES = ["payment_mode"]


def train_behavior_agent(random_state: int = 42):
    print("=" * 60)
    print("FIGMENT — Training Behavior Agent v1.3 (Personal Isolation Forest)")
    print("=" * 60)

    # 1. Load Dataset
    df = load_dataset("behavior_agent_transactions.csv")
    print(f"Loaded {len(df)} transactions from behavior_agent_transactions.csv")

    # Remove duplicate examples before any split; never let evaluation data train the model.
    df = df.drop_duplicates(subset=[column for column in NUMERICAL_FEATURES + CATEGORICAL_FEATURES if column in df.columns]).copy()
    required = NUMERICAL_FEATURES + CATEGORICAL_FEATURES
    missing = sorted(set(required) - set(df.columns))
    if missing:
        raise ValueError(f"Dataset is missing v1.2 behavior features: {missing}")

    # Inferred fraud percentage for contamination parameter.
    fraud_count = df["is_fraud"].sum() if "is_fraud" in df.columns else 0
    contamination = max(0.01, min(0.5, float(fraud_count / len(df))))
    print(f"Fraud transactions: {fraud_count}/{len(df)} ({contamination*100:.2f}%)")

    # Split before preprocessing and fit preprocessing only on training rows.
    train_df, validation_df = train_test_split(
        df, test_size=0.2, random_state=random_state,
        stratify=df["is_fraud"] if "is_fraud" in df.columns else None,
    )
    X_num = train_df[NUMERICAL_FEATURES].apply(pd.to_numeric, errors="coerce").fillna(0.0).values

    # Clean and uppercase categoricals
    df_cat = train_df[CATEGORICAL_FEATURES].fillna("UNKNOWN").astype(str).apply(lambda col: col.str.upper())
    
    encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    X_cat = encoder.fit_transform(df_cat)

    # Combine features
    X_all = np.hstack([X_num, X_cat])
    print(f"Feature matrix shape: {X_all.shape} ({len(NUMERICAL_FEATURES)} numerical + {X_cat.shape[1]} one-hot)")

    # 3. Standard Scaling
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_all)

    # 4. Train Isolation Forest
    model = IsolationForest(
        n_estimators=200,
        max_samples="auto",
        contamination=contamination,
        random_state=random_state,
        n_jobs=-1,
    )
    model.fit(X_scaled)

    # 5. Evaluate Anomaly Detection
    # IsolationForest: 1 for inliers (normal), -1 for outliers (anomalous)
    validation_num = validation_df[NUMERICAL_FEATURES].apply(pd.to_numeric, errors="coerce").fillna(0.0).values
    validation_cat = validation_df[CATEGORICAL_FEATURES].fillna("UNKNOWN").astype(str).apply(lambda col: col.str.upper())
    validation_scaled = scaler.transform(np.hstack([validation_num, encoder.transform(validation_cat)]))
    raw_pred = model.predict(validation_scaled)
    anomaly_pred = (raw_pred == -1).astype(int)  # 1 = Anomaly/Fraud, 0 = Normal
    
    # Decision function: lower values mean more anomalous
    scores = model.decision_function(validation_scaled)
    # Convert decision score to 0..1 risk probability (inverting score)
    # Typically scores range between ~ -0.3 and +0.3
    risk_probs = 1.0 - (scores - scores.min()) / (scores.max() - scores.min() + 1e-8)

    prec = 0.0
    rec = 0.0
    f1 = 0.0
    roc_auc = 0.0
    pr_auc = 0.0
    cm = []

    if "is_fraud" in validation_df.columns:
        y_true = validation_df["is_fraud"].values
        prec = float(precision_score(y_true, anomaly_pred, zero_division=0))
        rec = float(recall_score(y_true, anomaly_pred, zero_division=0))
        f1 = float(f1_score(y_true, anomaly_pred, zero_division=0))
        roc_auc = float(roc_auc_score(y_true, risk_probs))
        pr_auc = float(average_precision_score(y_true, risk_probs))
        cm = confusion_matrix(y_true, anomaly_pred).tolist()

        print("\n--- Evaluation Metrics vs Ground Truth ---")
        print(f"Precision: {prec:.4f}")
        print(f"Recall:    {rec:.4f}")
        print(f"F1-Score:  {f1:.4f}")
        print(f"ROC AUC:   {roc_auc:.4f}")
        print(f"PR AUC:    {pr_auc:.4f}")
        print("\nConfusion Matrix:")
        print(np.array(cm))
        print("\nClassification Report:\n", classification_report(y_true, anomaly_pred, target_names=["NORMAL", "ANOMALY"]))

    # 6. Save Artifacts
    model_path = get_model_path("behavior_model_v1_3.joblib")
    scaler_path = get_model_path("behavior_scaler.joblib")
    encoder_path = get_model_path("behavior_encoder.joblib")

    joblib.dump(model, model_path)
    joblib.dump(scaler, scaler_path)
    joblib.dump(encoder, encoder_path)
    print(f"\nSaved v1.3 model to: {model_path}")
    print(f"Saved scaler to:     {scaler_path}")
    print(f"Saved encoder to:    {encoder_path}")

    # 7. Save Metadata
    save_metadata({
        "behavior": {
            "model_file": "behavior_model_v1_3.joblib",
            "scaler_file": "behavior_scaler.joblib",
            "encoder_file": "behavior_encoder.joblib",
            "algorithm": "OneHotEncoder + StandardScaler + Isolation Forest",
            "version": "1.3.0",
            "numerical_features": NUMERICAL_FEATURES,
            "categorical_features": CATEGORICAL_FEATURES,
            "contamination": round(contamination, 4),
            "metrics": {
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
                "roc_auc": round(roc_auc, 4),
                "pr_auc": round(pr_auc, 4),
                "confusion_matrix": cm,
            },
        }
    })
    normal_scores = model.decision_function(X_scaled[train_df["is_fraud"].to_numpy() == 0])
    calibration = {
        "normal_score_p01": round(float(np.percentile(normal_scores, 1)), 8),
        "normal_score_p05": round(float(np.percentile(normal_scores, 5)), 8),
        "normal_score_p50": round(float(np.percentile(normal_scores, 50)), 8),
        "normal_score_p95": round(float(np.percentile(normal_scores, 95)), 8),
        "normal_score_p99": round(float(np.percentile(normal_scores, 99)), 8),
    }
    behavior_metadata_path = get_model_path("behavior_metadata.json")
    with open(behavior_metadata_path, "w", encoding="utf-8") as handle:
        import json
        json.dump({"version": "1.3.0", "numerical_features": NUMERICAL_FEATURES,
                   "categorical_features": CATEGORICAL_FEATURES, "contamination": round(contamination, 4),
                   "risk_calibration": calibration}, handle, indent=2)
    print(f"Updated Behavior Agent v1.3 metadata with decision-score calibration: {calibration}")
    return {
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "roc_auc": roc_auc,
        "pr_auc": pr_auc,
        "confusion_matrix": cm,
    }


if __name__ == "__main__":
    train_behavior_agent()
