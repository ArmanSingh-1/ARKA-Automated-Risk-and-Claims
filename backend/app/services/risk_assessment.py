import copy
import importlib.util
import json
import logging
import os
import threading

import joblib
import numpy as np

logger = logging.getLogger(__name__)

# ─── Artifact locations ──────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ARTIFACTS_DIR = os.path.normpath(os.path.join(BASE_DIR, "..", "ml_artifacts"))
MODEL_PATH = os.path.join(ARTIFACTS_DIR, "arka_global_sgd.joblib")
SCALER_PATH = os.path.join(ARTIFACTS_DIR, "arka_scaler.joblib")
META_PATH = os.path.join(ARTIFACTS_DIR, "arka_meta.json")
TRAIN_SCRIPT = os.path.normpath(os.path.join(BASE_DIR, "..", "..", "scripts", "train_global_model.py"))

# Standardised features are clipped to ±this many sigma, so an unusual input can
# not extrapolate the linear model to absurd incomes.
MAX_SIGMA = 5.0

# Populated by load_artifacts(); read them through the helpers below (or this
# module's attributes), never `from ... import global_model`, which would freeze
# the value at import time.
global_model = None
global_scaler = None
model_meta: dict = {}

_load_lock = threading.Lock()


class ModelNotLoadedError(RuntimeError):
    """Raised when a prediction is requested but the ML artifacts are missing."""


def models_loaded() -> bool:
    return global_model is not None and global_scaler is not None


def load_artifacts() -> bool:
    """(Re)load the model, scaler and metadata from disk. Returns True on success."""
    global global_model, global_scaler, model_meta
    try:
        model = joblib.load(MODEL_PATH)
        scaler = joblib.load(SCALER_PATH)
    except FileNotFoundError:
        global_model = global_scaler = None
        model_meta = {}
        logger.warning("⚠️ Global model artifacts missing! Run scripts/train_global_model.py first.")
        return False

    meta: dict = {}
    try:
        with open(META_PATH, encoding="utf-8") as f:
            meta = json.load(f)
    except (FileNotFoundError, ValueError):
        logger.warning("ML metadata (arka_meta.json) missing — using built-in defaults.")

    global_model, global_scaler, model_meta = model, scaler, meta
    logger.info("✅ Global SGD regressor and scaler loaded successfully.")
    return True


def train_if_missing() -> bool:
    """
    Train the artifacts from backend/data/ARKA_1.csv when they are not on disk,
    then load them. Called once at server start so a fresh deploy works without a
    separate build step. Set ARKA_AUTO_TRAIN=false to disable.
    """
    if models_loaded():
        return True
    if os.getenv("ARKA_AUTO_TRAIN", "true").strip().lower() in ("0", "false", "no", "off"):
        return False

    with _load_lock:
        if models_loaded():
            return True
        try:
            logger.info("ML artifacts missing — training them now (one-off, a few seconds)...")
            spec = importlib.util.spec_from_file_location("arka_train_global_model", TRAIN_SCRIPT)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.train_and_save_global_model(verbose=False)
        except Exception as e:
            logger.error("Automatic model training failed: %s", e)
            return False
        return load_artifacts()


load_artifacts()


def _default(name: str, fallback: float) -> float:
    return float(model_meta.get("feature_means", {}).get(name, fallback))


def estimate_distance_km(deliveries: float) -> float:
    """Rough weekly distance from delivery count, using the training km-per-order."""
    return float(deliveries) * float(model_meta.get("km_per_order", 2.85))


def _num(d: dict, key: str, default: float) -> float:
    """d[key] as a finite float; a missing key, None, NaN or junk falls back to `default`."""
    value = d.get(key)
    try:
        f = float(value)
    except (TypeError, ValueError):
        return float(default)
    return f if np.isfinite(f) else float(default)


def _row(d: dict) -> list:
    deliveries = _num(d, "deliveries", 0.0)
    return [
        deliveries,
        _num(d, "hours", 0.0),
        _num(d, "distance", estimate_distance_km(deliveries)),
        _num(d, "zone_risk", 0.5),
        # Missing rating -> the training mean (neutral), not a hard-coded 4.5.
        _num(d, "rating", _default("rating", 4.85)),
    ]


def _scale(X: np.ndarray) -> np.ndarray:
    return np.clip(global_scaler.transform(X), -MAX_SIGMA, MAX_SIGMA)


def calculate_personalized_baseline(user_history: list, current_week_features: dict) -> float:
    """
    Calculates the predicted baseline income using Ephemeral Fine-Tuning.

    :param user_history: List of dicts containing past weeks' data.
                         e.g. [{'deliveries': 120, 'hours': 40, 'distance': 300, 'zone_risk': 0.8, 'rating': 4.8, 'actual_income': 8500}, ...]
    :param current_week_features: Dict of the CURRENT week's features to predict against.
    """
    if not models_loaded():
        raise ModelNotLoadedError("ML models are not loaded. Cannot process claim.")

    # A rider with no deliveries and no hours has no weekly income. The linear model's
    # intercept would otherwise invent a few hundred rupees for them.
    if _num(current_week_features, "deliveries", 0.0) <= 0 and _num(current_week_features, "hours", 0.0) <= 0:
        return 0.0

    # 1. Format the target week's features for prediction
    X_current_scaled = _scale(np.array([_row(current_week_features)], dtype=float))

    # Only weeks with a usable actual_income can teach the model anything.
    user_history = [
        row for row in (user_history or [])
        if isinstance(row, dict) and np.isfinite(_num(row, "actual_income", float("nan")))
    ]

    # 2. If the user is new (probationary, < 12 usable weeks of data)
    # Just use the global model without any personal fine-tuning.
    if len(user_history) < 12:
        logger.info("User has <12 usable weeks of data. Using Global Baseline.")
        predicted_income = global_model.predict(X_current_scaled)[0]
        return max(0.0, float(predicted_income))

    # 3. IF USER HAS >= 12 WEEKS DATA: Ephemeral Fine-Tuning
    logger.info("Personalizing model using %d weeks of user history...", len(user_history))

    X_hist = np.array([_row(row) for row in user_history], dtype=float)
    y_hist = np.array([_num(row, "actual_income", 0.0) for row in user_history], dtype=float)
    X_hist_scaled = _scale(X_hist)

    # CREATE A TEMPORARY IN-MEMORY COPY OF THE GLOBAL MODEL
    temp_personal_model = copy.deepcopy(global_model)

    # .partial_fit() nudges the weights toward the user's specific history
    temp_personal_model.partial_fit(X_hist_scaled, y_hist)

    predicted_income = temp_personal_model.predict(X_current_scaled)[0]

    # The temp_personal_model is destroyed instantly when this function returns
    return max(0.0, float(predicted_income))
