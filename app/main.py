"""Model API: taxi trip duration predictions with Prometheus metrics.

    uvicorn app.main:app --port 8000

- POST /predict    one trip, or {"trips": [...]}
- GET  /health     readiness: is the model loaded?
- GET  /livez      liveness: is the process alive?
- GET  /model-info model metadata (validation RMSE/MAE, training month)
- GET  /metrics    Prometheus: request count, latency histogram, errors, predictions
"""

import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

from app.features import FEATURES, add_features

MODEL_DIR = Path(os.getenv("MODEL_DIR", "model"))
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
log = logging.getLogger("model-api")

REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram("http_request_duration_seconds", "Request latency", ["path"],
                    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5))
ERRORS = Counter("http_errors_total", "Responses with status >= 500", ["path"])
PREDICTIONS = Counter("predictions_total", "Number of trips predicted")


class Trip(BaseModel):
    PULocationID: int = Field(ge=1, le=265)
    DOLocationID: int = Field(ge=1, le=265)
    trip_distance: float = Field(ge=0, le=100)
    pickup_datetime: datetime

    model_config = {"json_schema_extra": {"examples": [{
        "PULocationID": 43, "DOLocationID": 151, "trip_distance": 1.8,
        "pickup_datetime": "2024-03-05T08:30:00"}]}}


class Batch(BaseModel):
    trips: list[Trip] = Field(min_length=1, max_length=1000)


def load_model():
    """Separate function so tests can use a dummy model."""
    model = joblib.load(MODEL_DIR / "model.joblib")
    meta = json.loads((MODEL_DIR / "metadata.json").read_text())
    return model, meta


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.model, app.state.meta = load_model()
    log.info("model loaded: %s", app.state.meta)
    yield


app = FastAPI(title="Taxi trip duration model API", version="1.0", lifespan=lifespan)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    path = request.url.path
    start = time.perf_counter()
    try:
        response = await call_next(request)
        status = response.status_code
    except Exception:
        status = 500
        raise
    finally:
        if path != "/metrics":  # don't count Prometheus' own scrapes
            LATENCY.labels(path).observe(time.perf_counter() - start)
            REQUESTS.labels(request.method, path, str(status)).inc()
            if status >= 500:
                ERRORS.labels(path).inc()
    return response


@app.post("/predict")
def predict(body: Trip | Batch) -> dict:
    trips = body.trips if isinstance(body, Batch) else [body]
    features = add_features(pd.DataFrame([t.model_dump() for t in trips]))
    try:
        predictions = app.state.model.predict(features[FEATURES])
    except Exception as error:
        raise HTTPException(500, f"prediction failed: {error}") from error
    PREDICTIONS.inc(len(trips))
    return {"predicted_duration_min": [round(float(p), 2) for p in predictions]}


@app.get("/health")
def health():
    if getattr(app.state, "model", None) is None:
        raise HTTPException(503, "model not loaded")
    return {"status": "ok"}


@app.get("/livez")
def livez():
    return {"status": "alive"}


@app.get("/model-info")
def model_info():
    return app.state.meta


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
