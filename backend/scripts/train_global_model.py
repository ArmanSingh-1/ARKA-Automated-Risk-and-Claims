"""
Train the ARKA global baseline-income model.

Usage (from backend/):   uv run python scripts/train_global_model.py

Writes to app/ml_artifacts/:
  arka_global_sgd.joblib   the SGDRegressor
  arka_scaler.joblib       the StandardScaler fitted on the same features
  arka_meta.json           feature means/ranges + metrics, used at inference time

Design notes (why the features look the way they do)
----------------------------------------------------
ARKA_1.csv holds ORDER-level rows with no rider or week id, so we group
consecutive rows into synthetic "weeks". Earlier versions used fixed 150-order
chunks, which made `deliveries` a constant (std 0) and produced a model that
extrapolated wildly on real inputs. Now:

* Week sizes are drawn at random (60–180 orders, fixed seed => reproducible), so
  weekly deliveries genuinely vary like a real rider's weeks do.
* `hours` is the total order-to-delivery time (Time_Taken_min), i.e. the time a
  rider is actually on the clock for orders. This is on the same scale as the
  weekly hours users enter (tens of hours), unlike the old Riding_Time_min sum
  (~10 h) which put every live user 90+ sigma outside the training range.
* `rating` is a proxy derived from delivery times and barely varies, so at
  inference it is imputed with the TRAINING MEAN instead of a hard-coded 4.5
  (which was ~99 sigma below the training distribution).
* The scaler and model are fitted on plain numpy arrays, so inference with numpy
  arrays raises no "X does not have valid feature names" warning.
"""

import json
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import SGDRegressor
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

FEATURES = ["deliveries", "hours", "distance", "zone_risk", "rating"]
MIN_ORDERS_PER_WEEK = 60
MAX_ORDERS_PER_WEEK = 180
SEED = 42

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CSV = os.path.join(BASE_DIR, "..", "data", "ARKA_1.csv")
DEFAULT_ARTIFACTS_DIR = os.path.join(BASE_DIR, "..", "app", "ml_artifacts")


def prepare_global_data(csv_path: str) -> pd.DataFrame:
    """Aggregate order-level rows into one row per synthetic week."""
    print(f"Loading data from {csv_path}...")
    df = pd.read_csv(csv_path)

    rng = np.random.default_rng(SEED)
    sizes, covered = [], 0
    while covered < len(df):
        size = int(rng.integers(MIN_ORDERS_PER_WEEK, MAX_ORDERS_PER_WEEK + 1))
        sizes.append(size)
        covered += size
    df["week_id"] = np.repeat(np.arange(len(sizes)), sizes)[: len(df)]

    g = df.groupby("week_id")
    weekly = pd.DataFrame({
        "deliveries":  g.size(),
        "hours":       g["Time_Taken_min"].sum() / 60.0,
        "distance":    g["Distance_Covered_km"].sum(),
        "zone_risk":   g["Demand_Surge"].mean(),               # demand surge as zone-risk proxy
        "rating":      5.0 - g["Time_Taken_min"].mean() / 100.0,  # delivery-time based proxy
        "income":      g["Known_Fees"].sum() + g["Tip_Amount"].sum() + g["Effort_Surcharge_INR"].sum(),
    })

    # The last chunk can be a handful of orders — not a realistic week.
    weekly = weekly[weekly["deliveries"] >= MIN_ORDERS_PER_WEEK // 2].copy()

    # Normalise the zone-risk proxy to 0–1 (guard against a constant column).
    z = weekly["zone_risk"]
    span = z.max() - z.min()
    weekly["zone_risk"] = (z - z.min()) / span if span > 0 else 0.5

    # Remember per-order distance so inference can estimate km from deliveries.
    weekly.attrs["km_per_order"] = float(df["Distance_Covered_km"].mean())
    return weekly.reset_index(drop=True)


def train_and_save_global_model(
    csv_path: str = DEFAULT_CSV,
    artifacts_dir: str = DEFAULT_ARTIFACTS_DIR,
    verbose: bool = True,
) -> dict:
    """Train, sanity-check and save the artifacts. Returns the metadata dict."""
    os.makedirs(artifacts_dir, exist_ok=True)

    try:
        weekly = prepare_global_data(csv_path)
    except FileNotFoundError as e:
        raise FileNotFoundError(
            f"Training data not found at {csv_path}. Place ARKA_1.csv in backend/data/."
        ) from e

    X = weekly[FEATURES].to_numpy(dtype=float)
    y = weekly["income"].to_numpy(dtype=float)
    if verbose:
        print(f"Training global model on {len(weekly)} synthetic weeks...")

    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=SEED)

    # Scale the features (SGD is very sensitive to unscaled data)
    scaler = StandardScaler().fit(X_train)
    model = SGDRegressor(max_iter=2000, tol=1e-4, random_state=SEED)
    model.fit(scaler.transform(X_train), y_train)

    r2_test = float(model.score(scaler.transform(X_test), y_test))

    # Refit on everything for the shipped artifacts.
    scaler = StandardScaler().fit(X)
    model = SGDRegressor(max_iter=2000, tol=1e-4, random_state=SEED).fit(scaler.transform(X), y)

    meta = {
        "features": FEATURES,
        "n_weeks": int(len(weekly)),
        "r2_holdout": round(r2_test, 4),
        "feature_means": {f: float(weekly[f].mean()) for f in FEATURES},
        "feature_min":   {f: float(weekly[f].min()) for f in FEATURES},
        "feature_max":   {f: float(weekly[f].max()) for f in FEATURES},
        "km_per_order":  weekly.attrs.get("km_per_order", 2.85),
        "income_min":    float(y.min()),
        "income_max":    float(y.max()),
    }

    # Sanity check: a typical rider must land in a believable income band.
    ref = np.array([[100, 40, 100 * meta["km_per_order"], 0.6, meta["feature_means"]["rating"]]])
    ref_pred = float(model.predict(np.clip(scaler.transform(ref), -5, 5))[0])
    if not (4000 <= ref_pred <= 16000):
        raise RuntimeError(
            f"Sanity check failed: reference rider predicted ₹{ref_pred:,.0f}/week "
            "(expected ₹4,000–₹16,000). Refusing to save artifacts."
        )
    meta["reference_rider_prediction"] = round(ref_pred, 2)

    joblib.dump(model,  os.path.join(artifacts_dir, "arka_global_sgd.joblib"))
    joblib.dump(scaler, os.path.join(artifacts_dir, "arka_scaler.joblib"))
    with open(os.path.join(artifacts_dir, "arka_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    if verbose:
        print(f"Holdout R²: {r2_test:.3f} · reference rider: ₹{ref_pred:,.0f}/week")
        print("✅ Global Model, Scaler & metadata saved to app/ml_artifacts/")
    return meta


if __name__ == "__main__":
    train_and_save_global_model()
