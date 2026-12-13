import os
import joblib
import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split

FEATURE_COLUMNS = [
    "amount",
    "transaction_hour",
    "merchant_risk_score",
    "distance_from_home_km",
    "tx_count_last_1h",
    "avg_tx_amount_30d",
    "is_foreign_ip",
    "is_card_present",
]


def generate_fraud_dataset(n_samples: int = 10000, random_state: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(random_state)

    amount = np.round(rng.lognormal(mean=3.8, sigma=1.1, size=n_samples), 2)
    transaction_hour = rng.integers(0, 24, size=n_samples)
    merchant_risk_score = np.round(rng.uniform(0.05, 0.95, size=n_samples), 3)
    distance_from_home_km = np.round(rng.exponential(scale=18.0, size=n_samples), 2)
    tx_count_last_1h = rng.poisson(lam=1.4, size=n_samples)
    avg_tx_amount_30d = np.round(rng.lognormal(mean=3.6, sigma=0.7, size=n_samples), 2)
    is_foreign_ip = rng.binomial(n=1, p=0.12, size=n_samples)
    is_card_present = rng.binomial(n=1, p=0.75, size=n_samples)

    amount_ratio = amount / np.maximum(avg_tx_amount_30d, 1.0)
    odd_hour = ((transaction_hour <= 4) | (transaction_hour >= 23)).astype(float)
    cnp = (1 - is_card_present).astype(float)

    fraud_logits = (
        -4.2
        + 0.45 * np.clip(amount_ratio, 0, 15)
        + 2.4 * merchant_risk_score
        + 0.015 * np.clip(distance_from_home_km, 0, 300)
        + 0.35 * tx_count_last_1h
        + 1.3 * is_foreign_ip
        + 0.9 * cnp
        + 0.8 * odd_hour
    )
    fraud_prob = 1.0 / (1.0 + np.exp(-fraud_logits))
    is_fraud = rng.binomial(n=1, p=fraud_prob)

    df = pd.DataFrame({
        "amount": amount,
        "transaction_hour": transaction_hour,
        "merchant_risk_score": merchant_risk_score,
        "distance_from_home_km": distance_from_home_km,
        "tx_count_last_1h": tx_count_last_1h,
        "avg_tx_amount_30d": avg_tx_amount_30d,
        "is_foreign_ip": is_foreign_ip,
        "is_card_present": is_card_present,
        "is_fraud": is_fraud,
    })
    return df


def train_and_log_model(
    n_estimators: int = 150,
    max_depth: int = 12,
    random_state: int = 42,
) -> None:
    os.makedirs("artifacts", exist_ok=True)
    os.makedirs("data", exist_ok=True)

    df = generate_fraud_dataset(n_samples=12000, random_state=random_state)
    df.to_csv("data/transactions.csv", index=False)

    X = df[FEATURE_COLUMNS]
    y = df["is_fraud"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=random_state, stratify=y
    )

    mlflow.set_tracking_uri("sqlite:////home/raja_ehtasham/fraud-mlops/mlflow.db")
    mlflow.set_experiment("real_time_fraud_detection")

    with mlflow.start_run(run_name="rf_fraud_baseline"):
        model = RandomForestClassifier(
            n_estimators=n_estimators,
            max_depth=max_depth,
            class_weight="balanced",
            random_state=random_state,
            n_jobs=-1,
        )
        model.fit(X_train, y_train)

        y_pred = model.predict(X_test)
        y_proba = model.predict_proba(X_test)[:, 1]

        precision = precision_score(y_test, y_pred, zero_division=0)
        recall = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)
        roc_auc = roc_auc_score(y_test, y_proba)

        mlflow.log_params({
            "model_type": "RandomForestClassifier",
            "random_state": random_state,
            "n_estimators": n_estimators,
            "max_depth": max_depth,
            "class_weight": "balanced",
            "features": ",".join(FEATURE_COLUMNS),
        })
        mlflow.log_metrics({
            "precision": round(float(precision), 4),
            "recall": round(float(recall), 4),
            "f1_score": round(float(f1), 4),
            "roc_auc": round(float(roc_auc), 4),
        })

        local_model_path = "artifacts/fraud_rf_model.joblib"
        joblib.dump(model, local_model_path)
        mlflow.log_artifact(local_model_path, artifact_path="model_artifact")
        mlflow.sklearn.log_model(model, artifact_path="rf_sklearn_model", skops_trusted_types=["sklearn.tree._tree.Tree"])

        print(f"Precision: {precision:.4f} | Recall: {recall:.4f} | F1: {f1:.4f} | ROC-AUC: {roc_auc:.4f}")
        print("\nClassification Report:")
        print(classification_report(y_test, y_pred, target_names=["Legitimate", "Fraudulent"]))
        print(f"Saved model artifact to {local_model_path} and logged run to ./mlruns")


if __name__ == "__main__":
    import random
    import time

    run_seed = int(os.getenv("RANDOM_STATE", (int(time.time() * 1000) + random.randint(1, 999)) % 100000))
    run_estimators = int(os.getenv("N_ESTIMATORS", random.choice([80, 110, 150, 190, 230, 280])))
    run_max_depth = int(os.getenv("MAX_DEPTH", random.choice([6, 8, 10, 12, 15, 20])))

    train_and_log_model(
        n_estimators=run_estimators,
        max_depth=run_max_depth,
        random_state=run_seed,
    )
