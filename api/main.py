import os
import time
from pathlib import Path
from typing import Literal

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from starlette.responses import Response

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = Path(os.getenv("MODEL_PATH", BASE_DIR / "artifacts" / "fraud_rf_model.joblib"))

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

PREDICTIONS_TOTAL = Counter(
    "fraud_predictions_total",
    "Total fraud predictions served by outcome and risk level",
    ["outcome", "risk_level"],
)

PREDICTION_LATENCY = Histogram(
    "fraud_prediction_latency_seconds",
    "Latency of fraud prediction requests in seconds",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)

FRAUD_PROBABILITY = Histogram(
    "fraud_prediction_probability",
    "Distribution of predicted fraud probabilities",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)

app = FastAPI(
    title="Real-Time Fraud Detection API",
    description="Scores financial transactions in real time using a Scikit-learn Random Forest model.",
    version="1.0.0",
)

model = None


class TransactionInput(BaseModel):
    amount: float = Field(..., gt=0, description="Transaction amount")
    transaction_hour: int = Field(..., ge=0, le=23, description="Hour of day (0-23)")
    merchant_risk_score: float = Field(..., ge=0.0, le=1.0, description="Merchant risk score (0.0-1.0)")
    distance_from_home_km: float = Field(..., ge=0.0, description="Distance from cardholder home in km")
    tx_count_last_1h: int = Field(..., ge=0, description="Number of transactions in the past 1 hour")
    avg_tx_amount_30d: float = Field(..., gt=0, description="30-day average transaction amount")
    is_foreign_ip: int = Field(..., ge=0, le=1, description="1 if foreign IP, else 0")
    is_card_present: int = Field(..., ge=0, le=1, description="1 if card present, else 0")


class PredictionResponse(BaseModel):
    is_fraud: int
    decision: Literal["Fraudulent", "Legitimate"]
    fraud_probability: float
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    latency_ms: float


def _risk_level(prob: float) -> Literal["LOW", "MEDIUM", "HIGH"]:
    if prob >= 0.75:
        return "HIGH"
    if prob >= 0.40:
        return "MEDIUM"
    return "LOW"


@app.on_event("startup")
def load_model() -> None:
    global model
    if not MODEL_PATH.exists():
        raise RuntimeError(f"Model artifact not found at {MODEL_PATH}. Run 'python3 src/train.py' first.")
    model = joblib.load(MODEL_PATH)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "model_loaded": model is not None,
        "model_path": str(MODEL_PATH),
    }


@app.post("/predict", response_model=PredictionResponse)
def predict(tx: TransactionInput) -> PredictionResponse:
    if model is None:
        raise HTTPException(status_code=503, detail="Model is not loaded")

    start = time.perf_counter()
    row = pd.DataFrame([{col: getattr(tx, col) for col in FEATURE_COLUMNS}], columns=FEATURE_COLUMNS)
    prob = float(model.predict_proba(row)[0, 1])
    pred = int(prob >= 0.5)
    elapsed = time.perf_counter() - start

    decision: Literal["Fraudulent", "Legitimate"] = "Fraudulent" if pred == 1 else "Legitimate"
    risk = _risk_level(prob)

    PREDICTIONS_TOTAL.labels(outcome=decision, risk_level=risk).inc()
    PREDICTION_LATENCY.observe(elapsed)
    FRAUD_PROBABILITY.observe(prob)

    return PredictionResponse(
        is_fraud=pred,
        decision=decision,
        fraud_probability=round(prob, 4),
        risk_level=risk,
        latency_ms=round(elapsed * 1000.0, 2),
    )


@app.get("/metrics")
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
