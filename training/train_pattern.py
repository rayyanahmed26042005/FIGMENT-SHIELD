"""
FIGMENT — Pattern Agent Training Pipeline.
Trains a TF-IDF + Logistic Regression scam message classifier.
Saves:
  - app/models/pattern_model.joblib
  - app/models/pattern_vectorizer.joblib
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
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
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
    clean_text_for_pattern,
    get_model_path,
    save_metadata,
)


def train_pattern_agent(test_size: float = 0.2, random_state: int = 42):
    print("=" * 60)
    print("FIGMENT — Training Pattern Agent (TF-IDF + Logistic Regression)")
    print("=" * 60)

    # 1. Load Dataset
    df = load_dataset("pattern_agent_dataset.csv")
    print(f"Loaded {len(df)} records from pattern_agent_dataset.csv")

    # 2. Text Normalization
    df["cleaned_text"] = df["message_text"].apply(clean_text_for_pattern)
    df["target"] = (df["label"].str.upper() == "FRAUD").astype(int)

    X = df["cleaned_text"]
    y = df["target"]

    # 3. Train/Test Split
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=y
    )
    print(f"Training samples: {len(X_train)} | Test samples: {len(X_test)}")

    # 4. TF-IDF Vectorization
    vectorizer = TfidfVectorizer(
        max_features=1000,
        ngram_range=(1, 2),
        sublinear_tf=True,
        strip_accents="unicode",
    )
    X_train_vec = vectorizer.fit_transform(X_train)
    X_test_vec = vectorizer.transform(X_test)

    # 5. Model Training (Logistic Regression with balanced class weights)
    model = LogisticRegression(
        C=1.0,
        max_iter=1000,
        class_weight="balanced",
        random_state=random_state,
        solver="liblinear",
    )
    model.fit(X_train_vec, y_train)

    # 6. Evaluation
    y_pred = model.predict(X_test_vec)
    y_prob = model.predict_proba(X_test_vec)[:, 1]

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
    print("\nClassification Report:\n", classification_report(y_test, y_pred, target_names=["LEGITIMATE", "FRAUD"]))

    # 7. Save Artifacts
    model_path = get_model_path("pattern_model.joblib")
    vec_path = get_model_path("pattern_vectorizer.joblib")

    joblib.dump(model, model_path)
    joblib.dump(vectorizer, vec_path)
    print(f"\nSaved model to:      {model_path}")
    print(f"Saved vectorizer to: {vec_path}")

    # 8. Save Metadata
    save_metadata({
        "pattern": {
            "model_file": "pattern_model.joblib",
            "vectorizer_file": "pattern_vectorizer.joblib",
            "algorithm": "TF-IDF + Logistic Regression",
            "version": "1.0.0",
            "classes": ["LEGITIMATE", "FRAUD"],
            "features": ["message_text_tfidf"],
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
    print("Updated app/models/metadata.json with Pattern Agent metadata.")
    return {
        "accuracy": acc,
        "precision": prec,
        "recall": rec,
        "f1": f1,
        "roc_auc": roc_auc,
        "confusion_matrix": cm,
    }


if __name__ == "__main__":
    train_pattern_agent()
