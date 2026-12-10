"""Train the Random Forest crop recommendation model and save crop_model.pkl."""

import os
import pickle
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

# Allow running directly via `python ml/train_model.py`
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import Config  # noqa: E402

FEATURE_COLUMNS = ["N", "P", "K", "temperature", "humidity", "ph", "rainfall"]

# Clearly labelled development fallback profiles (not a substitute for field trials)
SYNTHETIC_CROP_PROFILES = {
    "rice": {"N": (80, 12), "P": (48, 8), "K": (40, 6), "temperature": (24, 3), "humidity": (82, 5), "ph": (6.4, 0.5), "rainfall": (220, 35)},
    "maize": {"N": (78, 12), "P": (48, 8), "K": (20, 4), "temperature": (23, 3), "humidity": (65, 7), "ph": (6.2, 0.5), "rainfall": (85, 18)},
    "chickpea": {"N": (40, 8), "P": (68, 9), "K": (80, 10), "temperature": (19, 3), "humidity": (17, 4), "ph": (7.2, 0.5), "rainfall": (80, 14)},
    "kidneybeans": {"N": (20, 6), "P": (68, 8), "K": (20, 4), "temperature": (20, 3), "humidity": (22, 4), "ph": (5.8, 0.3), "rainfall": (105, 18)},
    "cotton": {"N": (118, 14), "P": (46, 8), "K": (20, 4), "temperature": (24, 2.5), "humidity": (80, 5), "ph": (6.9, 0.5), "rainfall": (80, 15)},
    "coffee": {"N": (100, 12), "P": (29, 6), "K": (30, 5), "temperature": (25, 2), "humidity": (59, 6), "ph": (6.8, 0.4), "rainfall": (158, 25)},
    "mango": {"N": (20, 6), "P": (27, 6), "K": (30, 5), "temperature": (31, 2.5), "humidity": (50, 5), "ph": (5.8, 0.5), "rainfall": (95, 12)},
    "banana": {"N": (100, 12), "P": (82, 10), "K": (50, 6), "temperature": (27, 2), "humidity": (80, 4), "ph": (6.0, 0.4), "rainfall": (105, 14)},
    "watermelon": {"N": (100, 12), "P": (17, 5), "K": (50, 6), "temperature": (26, 2), "humidity": (85, 4), "ph": (6.5, 0.4), "rainfall": (50, 8)},
    "wheat": {"N": (85, 10), "P": (45, 7), "K": (42, 6), "temperature": (16, 3), "humidity": (55, 7), "ph": (6.6, 0.4), "rainfall": (65, 12)},
    "coconut": {"N": (22, 6), "P": (17, 5), "K": (31, 5), "temperature": (27, 2), "humidity": (94, 3), "ph": (6.0, 0.4), "rainfall": (175, 25)},
    "mothbeans": {"N": (21, 6), "P": (48, 7), "K": (20, 4), "temperature": (28, 2.5), "humidity": (53, 6), "ph": (6.8, 0.6), "rainfall": (51, 10)},
}


def generate_synthetic_dataset(samples_per_crop: int = 100, seed: int = 42) -> pd.DataFrame:
    """Create a labelled development fallback dataset when public CSV is unavailable."""
    rng = np.random.default_rng(seed)
    rows = []
    for crop, specs in SYNTHETIC_CROP_PROFILES.items():
        for _ in range(samples_per_crop):
            row = {"label": crop}
            for col in FEATURE_COLUMNS:
                mean, std = specs[col]
                val = rng.normal(mean, std)
                if col == "ph":
                    val = float(np.clip(val, 3.5, 9.5))
                elif col == "humidity":
                    val = float(np.clip(val, 10.0, 99.0))
                else:
                    val = float(max(0.0, val))
                row[col] = round(val, 2)
            rows.append(row)
    return pd.DataFrame(rows)


def load_training_dataframe(dataset_dir: str) -> tuple[pd.DataFrame, str, str]:
    """Load public CSV if present, otherwise generate synthetic fallback."""
    csv_path = os.path.join(dataset_dir, "Crop_recommendation.csv")
    if os.path.exists(csv_path):
        df = pd.read_csv(csv_path)
        missing = [c for c in FEATURE_COLUMNS + ["label"] if c not in df.columns]
        if missing:
            raise ValueError(f"Dataset missing required columns: {missing}")
        return (
            df,
            "public_csv",
            f"Loaded public dataset from {csv_path} ({len(df)} samples).",
        )

    df = generate_synthetic_dataset(samples_per_crop=100, seed=42)
    return (
        df,
        "synthetic_development_fallback",
        "No external Crop_recommendation.csv found; trained on synthetic development fallback dataset. Not scientifically validated for real field deployment.",
    )


def train_and_save_model(
    model_path: str = Config.MODEL_PATH,
    dataset_dir: str = Config.DATASET_DIR,
) -> dict:
    """Train RandomForestClassifier and serialize model bundle with metadata."""
    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    os.makedirs(dataset_dir, exist_ok=True)

    df, dataset_type, dataset_note = load_training_dataframe(dataset_dir)
    X = df[FEATURE_COLUMNS]
    y = df["label"].astype(str)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    clf = RandomForestClassifier(
        n_estimators=150,
        max_depth=14,
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)
    preds = clf.predict(X_test)
    acc = float(accuracy_score(y_test, preds))

    # Store per-crop feature mean/std for human-readable suitability explanations
    crop_profiles = {}
    for label, group in df.groupby("label"):
        crop_profiles[str(label)] = {
            col: {
                "mean": round(float(group[col].mean()), 2),
                "min": round(float(group[col].min()), 2),
                "max": round(float(group[col].max()), 2),
            }
            for col in FEATURE_COLUMNS
        }

    feature_importances = {
        col: round(float(imp), 4)
        for col, imp in zip(FEATURE_COLUMNS, clf.feature_importances_)
    }

    bundle = {
        "model": clf,
        "feature_columns": FEATURE_COLUMNS,
        "classes": [str(c) for c in clf.classes_],
        "crop_profiles": crop_profiles,
        "feature_importances": feature_importances,
        "metadata": {
            "algorithm": "RandomForestClassifier (scikit-learn)",
            "n_estimators": 150,
            "dataset_type": dataset_type,
            "dataset_note": dataset_note,
            "sample_count": int(len(df)),
            "crop_count": int(y.nunique()),
            "validation_accuracy": round(acc, 4),
            "trained_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "scientifically_validated": dataset_type == "public_csv",
        },
    }

    with open(model_path, "wb") as f:
        pickle.dump(bundle, f)

    return bundle["metadata"]


if __name__ == "__main__":
    meta = train_and_save_model()
    print("Model trained successfully:")
    for k, v in meta.items():
        print(f"  {k}: {v}")
