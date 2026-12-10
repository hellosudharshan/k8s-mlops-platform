import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.dummy import DummyRegressor

from app import features, main

TRIP = {"PULocationID": 43, "DOLocationID": 151, "trip_distance": 1.8,
        "pickup_datetime": "2024-03-05T08:30:00"}


@pytest.fixture
def client(monkeypatch):
    """The API with a tiny dummy model (always predicts 12.5 minutes)."""
    X = features.add_features(pd.DataFrame([TRIP, {**TRIP, "trip_distance": 4.0}]))
    dummy = features.make_pipeline(DummyRegressor(strategy="constant", constant=12.5))
    dummy.fit(X[features.FEATURES], [10.0, 15.0])
    meta = {"model": "dummy", "val_rmse": 1.0}
    monkeypatch.setattr(main, "load_model", lambda: (dummy, meta))
    with TestClient(main.app) as test_client:
        yield test_client


def test_health_and_liveness(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/livez").json() == {"status": "alive"}


def test_predict_one_and_batch(client):
    assert client.post("/predict", json=TRIP).json() == {"predicted_duration_min": [12.5]}
    batch = client.post("/predict", json={"trips": [TRIP, TRIP, TRIP]}).json()
    assert batch["predicted_duration_min"] == [12.5, 12.5, 12.5]


@pytest.mark.parametrize("bad", [{**TRIP, "PULocationID": 0}, {**TRIP, "trip_distance": -2},
                                 {**TRIP, "pickup_datetime": "yesterday"}, {"trips": []}])
def test_invalid_input_is_rejected(client, bad):
    assert client.post("/predict", json=bad).status_code == 422


def test_model_info(client):
    assert client.get("/model-info").json()["model"] == "dummy"


def test_metrics_count_requests_and_predictions(client):
    before = _metric(client, "predictions_total")
    client.post("/predict", json={"trips": [TRIP, TRIP]})
    text = client.get("/metrics").text
    assert _metric(client, "predictions_total") == before + 2
    assert 'http_requests_total{method="POST",path="/predict",status="200"}' in text
    assert "http_request_duration_seconds_bucket" in text


def _metric(client, name: str) -> float:
    for line in client.get("/metrics").text.splitlines():
        if line.startswith(name + " "):
            return float(line.split()[1])
    return 0.0
