"""Trains the model that is baked into the Docker image (runs during `docker build`).

Same features and the best LightGBM settings as hellosudharshan/taxi-duration-mlops
(num_leaves=63, learning_rate=0.1, n_estimators=200). Trained on January 2024 and
checked on February 2024 of the public NYC TLC green taxi data, so the API image
needs no MLflow server at runtime.

    python -m app.train          -> model/model.joblib + model/metadata.json
"""

import json
from pathlib import Path

import joblib
import lightgbm as lgb
import requests
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from app.features import FEATURES, TARGET, load_month, make_pipeline

URL = "https://d37ci6vzurychx.cloudfront.net/trip-data/green_tripdata_{month}.parquet"
TRAIN_MONTH, VAL_MONTH = "2024-01", "2024-02"
PARAMS = {"num_leaves": 63, "learning_rate": 0.1, "n_estimators": 200}
DATA, OUT = Path("data"), Path("model")


def download(month: str) -> Path:
    path = DATA / f"green_tripdata_{month}.parquet"
    if not path.exists():
        DATA.mkdir(exist_ok=True)
        response = requests.get(URL.format(month=month), timeout=120)
        response.raise_for_status()
        path.write_bytes(response.content)
    return path


def main() -> dict:
    train_df, val_df = load_month(download(TRAIN_MONTH)), load_month(download(VAL_MONTH))
    model = make_pipeline(lgb.LGBMRegressor(random_state=42, verbose=-1, **PARAMS))
    model.fit(train_df[FEATURES], train_df[TARGET])
    pred = model.predict(val_df[FEATURES])
    meta = {"model": "lightgbm", "params": PARAMS, "train_month": TRAIN_MONTH,
            "validation_month": VAL_MONTH, "train_rows": len(train_df),
            "val_rmse": round(float(root_mean_squared_error(val_df[TARGET], pred)), 3),
            "val_mae": round(float(mean_absolute_error(val_df[TARGET], pred)), 3)}
    OUT.mkdir(exist_ok=True)
    joblib.dump(model, OUT / "model.joblib")  # our own model, built in our own image
    (OUT / "metadata.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta))
    return meta


if __name__ == "__main__":
    main()
