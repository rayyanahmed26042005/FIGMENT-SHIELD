"""
FIGMENT — Comprehensive Multi-Model Evaluation Service.
Evaluates Pattern, Behavior, and Biometric agents on datasets.
Generates evaluation_report.json.
"""

import os
import sys
import json
import time
import numpy as np
import pandas as pd
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    confusion_matrix,
    classification_report,
    average_precision_score,
)

from app.models.model_registry import registry
from training.utils import load_dataset, clean_text_for_pattern, BASE_DIR
from training.train_behavior import NUMERICAL_FEATURES, CATEGORICAL_FEATURES
from training.train_biometric import BIOMETRIC_FEATURES


def evaluate_all_models() -> dict:
    print("=" * 60)
    print("FIGMENT — Running Full Model Evaluation Suite")
    print("=" * 60)

    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "models": {},
        "summary": {},
    }

    # ─────────────────────────────────────────────────────────────
    # 1. Evaluate Pattern Agent
    # ─────────────────────────────────────────────────────────────
    print("\n[1/3] Evaluating Pattern Agent...")
    pattern_model, pattern_vec = registry.get_pattern_model()
    if pattern_model is not None and pattern_vec is not None:
        df_p = load_dataset("pattern_agent_dataset.csv")
        df_p["cleaned"] = df_p["message_text"].apply(clean_text_for_pattern)
        y_true_p = (df_p["label"].str.upper() == "FRAUD").astype(int).values

        X_vec = pattern_vec.transform(df_p["cleaned"])
        y_pred_p = pattern_model.predict(X_vec)
        y_prob_p = pattern_model.predict_proba(X_vec)[:, 1]

        acc_p = float(accuracy_score(y_true_p, y_pred_p))
        prec_p = float(precision_score(y_true_p, y_pred_p, zero_division=0))
        rec_p = float(recall_score(y_true_p, y_pred_p, zero_division=0))
        f1_p = float(f1_score(y_true_p, y_pred_p, zero_division=0))
        roc_p = float(roc_auc_score(y_true_p, y_prob_p))
        cm_p = confusion_matrix(y_true_p, y_pred_p).tolist()

        report["models"]["pattern"] = {
            "status": "EVALUATED",
            "dataset_size": len(df_p),
            "algorithm": "TF-IDF + Logistic Regression",
            "metrics": {
                "accuracy": round(acc_p, 4),
                "precision": round(prec_p, 4),
                "recall": round(rec_p, 4),
                "f1": round(f1_p, 4),
                "roc_auc": round(roc_p, 4),
                "confusion_matrix": cm_p,
            },
        }
        print(f"Pattern Accuracy: {acc_p:.4f} | F1: {f1_p:.4f} | ROC AUC: {roc_p:.4f}")
    else:
        report["models"]["pattern"] = {"status": "NOT_LOADED", "error": "Model or vectorizer not found"}
        print("Pattern Agent model not loaded.")

    # ─────────────────────────────────────────────────────────────
    # 2. Evaluate Behavior Agent
    # ─────────────────────────────────────────────────────────────
    print("\n[2/3] Evaluating Behavior Agent...")
    beh_model, beh_scaler, beh_encoder = registry.get_behavior_model()
    if beh_model is not None and beh_scaler is not None and beh_encoder is not None:
        df_b = load_dataset("behavior_agent_transactions.csv")
        X_num = df_b[NUMERICAL_FEATURES].fillna(0).values
        df_cat = df_b[CATEGORICAL_FEATURES].fillna("UNKNOWN").astype(str).apply(lambda col: col.str.upper())
        X_cat = beh_encoder.transform(df_cat)
        X_all = np.hstack([X_num, X_cat])
        X_scaled = beh_scaler.transform(X_all)

        raw_pred = beh_model.predict(X_scaled)
        y_pred_b = (raw_pred == -1).astype(int)
        scores = beh_model.decision_function(X_scaled)
        risk_probs_b = 1.0 - (scores - scores.min()) / (scores.max() - scores.min() + 1e-8)

        if "is_fraud" in df_b.columns:
            y_true_b = df_b["is_fraud"].values
            prec_b = float(precision_score(y_true_b, y_pred_b, zero_division=0))
            rec_b = float(recall_score(y_true_b, y_pred_b, zero_division=0))
            f1_b = float(f1_score(y_true_b, y_pred_b, zero_division=0))
            roc_b = float(roc_auc_score(y_true_b, risk_probs_b))
            pr_b = float(average_precision_score(y_true_b, risk_probs_b))
            cm_b = confusion_matrix(y_true_b, y_pred_b).tolist()
            tn, fp, fn, tp = cm_b[0][0], cm_b[0][1], cm_b[1][0], cm_b[1][1]
            inference_sample = X_scaled[: min(1000, len(X_scaled))]
            start = time.perf_counter()
            beh_model.decision_function(inference_sample)
            average_latency_ms = ((time.perf_counter() - start) * 1000) / max(1, len(inference_sample))

            report["models"]["behavior"] = {
                "status": "EVALUATED",
                "dataset_size": len(df_b),
                "algorithm": "Isolation Forest + OneHot + StandardScaler",
                "metrics": {
                    "precision": round(prec_b, 4),
                    "recall": round(rec_b, 4),
                    "f1": round(f1_b, 4),
                    "roc_auc": round(roc_b, 4),
                    "pr_auc": round(pr_b, 4),
                    "confusion_matrix": cm_b,
                    "false_positive_rate": round(fp / max(1, fp + tn), 6),
                    "false_negative_rate": round(fn / max(1, fn + tp), 6),
                    "average_inference_latency_ms": round(average_latency_ms, 4),
                },
            }
            print(f"Behavior Precision: {prec_b:.4f} | Recall: {rec_b:.4f} | F1: {f1_b:.4f} | ROC AUC: {roc_b:.4f}")
    else:
        report["models"]["behavior"] = {"status": "NOT_LOADED", "error": "Model or preprocessors not found"}
        print("Behavior Agent model not loaded.")

    # ─────────────────────────────────────────────────────────────
    # 3. Evaluate Biometric Agent
    # ─────────────────────────────────────────────────────────────
    print("\n[3/3] Evaluating Biometric Agent...")
    bio_model, bio_scaler = registry.get_biometric_model()
    if bio_model is not None and bio_scaler is not None:
        df_bio = load_dataset("biometric_dataset.csv")
        y_true_bio = (df_bio["label"].str.upper() == "IMPOSTER").astype(int).values
        X_bio = df_bio[BIOMETRIC_FEATURES].values
        X_bio_scaled = bio_scaler.transform(X_bio)

        y_pred_bio = bio_model.predict(X_bio_scaled)
        y_prob_bio = bio_model.predict_proba(X_bio_scaled)[:, 1]

        acc_bio = float(accuracy_score(y_true_bio, y_pred_bio))
        prec_bio = float(precision_score(y_true_bio, y_pred_bio, zero_division=0))
        rec_bio = float(recall_score(y_true_bio, y_pred_bio, zero_division=0))
        f1_bio = float(f1_score(y_true_bio, y_pred_bio, zero_division=0))
        roc_bio = float(roc_auc_score(y_true_bio, y_prob_bio))
        cm_bio = confusion_matrix(y_true_bio, y_pred_bio).tolist()

        report["models"]["biometric"] = {
            "status": "EVALUATED",
            "dataset_size": len(df_bio),
            "algorithm": "StandardScaler + Random Forest",
            "metrics": {
                "accuracy": round(acc_bio, 4),
                "precision": round(prec_bio, 4),
                "recall": round(rec_bio, 4),
                "f1": round(f1_bio, 4),
                "roc_auc": round(roc_bio, 4),
                "confusion_matrix": cm_bio,
            },
        }
        print(f"Biometric Accuracy: {acc_bio:.4f} | F1: {f1_bio:.4f} | ROC AUC: {roc_bio:.4f}")
    else:
        report["models"]["biometric"] = {"status": "NOT_LOADED", "error": "Model or scaler not found"}
        print("Biometric Agent model not loaded.")

    # ─────────────────────────────────────────────────────────────
    # Summary & Report Saving
    # ─────────────────────────────────────────────────────────────
    total_evaluated = sum(1 for m in report["models"].values() if m.get("status") == "EVALUATED")
    report["summary"] = {
        "models_evaluated": total_evaluated,
        "total_models": 3,
        "all_passed": total_evaluated == 3,
    }

    out_file1 = os.path.join(BASE_DIR, "evaluation_report.json")
    out_file2 = os.path.join(BASE_DIR, "app", "models", "evaluation_report.json")

    with open(out_file1, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    with open(out_file2, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    print(f"\nEvaluation Report saved to: {out_file1}")
    return report


if __name__ == "__main__":
    evaluate_all_models()
