"""AI Crop Recommendation service using trained Random Forest model."""

import os
import pickle
import pandas as pd
from sqlalchemy.orm import Session

from config import Config
from ml.train_model import FEATURE_COLUMNS, train_and_save_model
from models import CropRecommendation, Sensor


class CropRecommendationService:
    """Loads RandomForest bundle, provides sensor prefill, and runs inference."""

    _bundle_cache: dict | None = None

    @classmethod
    def get_bundle(cls, model_path: str = Config.MODEL_PATH) -> dict:
        if cls._bundle_cache is not None and os.path.exists(model_path):
            return cls._bundle_cache
        if not os.path.exists(model_path):
            train_and_save_model(model_path=model_path)
        with open(model_path, "rb") as f:
            cls._bundle_cache = pickle.load(f)
        return cls._bundle_cache

    @classmethod
    def get_prefill_from_sensors(cls, session: Session) -> dict:
        """Prefill only fields backed by registered enabled sensors; never invent NPK/rainfall."""
        sensors = session.query(Sensor).filter(Sensor.enabled.is_(True)).all()
        by_type = {}
        for s in sensors:
            if s.current_value is not None and s.data_source in {"hardware", "simulated"}:
                by_type.setdefault(s.measurement_type, s)

        prefill = {
            "N": {"value": None, "source": "manual_required", "sensor_id": None, "note": "Capacitive soil moisture does not measure Nitrogen. Connect an NPK sensor or enter manually."},
            "P": {"value": None, "source": "manual_required", "sensor_id": None, "note": "Connect an NPK sensor or enter manually."},
            "K": {"value": None, "source": "manual_required", "sensor_id": None, "note": "Connect an NPK sensor or enter manually."},
            "temperature": {"value": None, "source": "manual_required", "sensor_id": None, "note": "No temperature sensor reading available."},
            "humidity": {"value": None, "source": "manual_required", "sensor_id": None, "note": "No humidity sensor reading available."},
            "ph": {"value": None, "source": "manual_required", "sensor_id": None, "note": "No soil pH sensor connected. Enter soil test pH manually."},
            "rainfall": {"value": None, "source": "manual_required", "sensor_id": None, "note": "FC-37 detects rain/wetness only, not rainfall quantity in mm. Enter seasonal rainfall manually."},
        }

        if "temperature" in by_type:
            s = by_type["temperature"]
            prefill["temperature"] = {
                "value": round(float(s.current_value), 2),
                "source": s.data_source,
                "sensor_id": s.sensor_id,
                "note": f"Prefilled from {s.name} ({s.data_source.upper()}).",
            }
        if "humidity" in by_type:
            s = by_type["humidity"]
            prefill["humidity"] = {
                "value": round(float(s.current_value), 2),
                "source": s.data_source,
                "sensor_id": s.sensor_id,
                "note": f"Prefilled from {s.name} ({s.data_source.upper()}).",
            }
        if "soil_ph" in by_type:
            s = by_type["soil_ph"]
            prefill["ph"] = {
                "value": round(float(s.current_value), 2),
                "source": s.data_source,
                "sensor_id": s.sensor_id,
                "note": f"Prefilled from {s.name} ({s.data_source.upper()}).",
            }

        # Include rain wetness status purely as context
        rain_sensor = by_type.get("rain_detected")
        rain_context = None
        if rain_sensor:
            rain_context = {
                "detected": bool(round(rain_sensor.current_value)),
                "source": rain_sensor.data_source,
                "note": "FC-37 reports wet/dry status only, not mm rainfall.",
            }

        return {"fields": prefill, "rain_context": rain_context}

    @classmethod
    def predict(
        cls,
        session: Session | None,
        payload: dict,
        save_history: bool = True,
    ) -> dict:
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object.")

        aliases = {
            "N": ["N", "n", "nitrogen"],
            "P": ["P", "p", "phosphorus"],
            "K": ["K", "k", "potassium"],
            "temperature": ["temperature", "temp"],
            "humidity": ["humidity"],
            "ph": ["ph", "soil_ph"],
            "rainfall": ["rainfall", "rainfall_mm"],
        }

        features = {}
        for col, keys in aliases.items():
            raw = None
            for k in keys:
                if k in payload and payload[k] not in (None, ""):
                    raw = payload[k]
                    break
            if raw is None:
                raise ValueError(f"Missing required feature '{col}'. Do not omit required agronomic inputs.")
            try:
                val = float(raw)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Feature '{col}' must be numeric.") from exc
            features[col] = val

        # Validate realistic physical bounds
        if not (0 <= features["ph"] <= 14):
            raise ValueError("Soil pH must be between 0 and 14.")
        if not (0 <= features["humidity"] <= 100):
            raise ValueError("Humidity must be between 0 and 100%.")
        if features["rainfall"] < 0 or features["N"] < 0 or features["P"] < 0 or features["K"] < 0:
            raise ValueError("Nutrient and rainfall values cannot be negative.")

        bundle = cls.get_bundle()
        model = bundle["model"]
        X_df = pd.DataFrame([[features[c] for c in FEATURE_COLUMNS]], columns=FEATURE_COLUMNS)

        probs = model.predict_proba(X_df)[0]
        classes = [str(c) for c in model.classes_]
        ranked = sorted(zip(classes, probs), key=lambda x: x[1], reverse=True)

        top_crop, top_prob = ranked[0]
        confidence = round(float(top_prob) * 100.0, 2)
        alternatives = [
            {"crop": crop, "confidence": round(float(prob) * 100.0, 2)}
            for crop, prob in ranked[1:4]
        ]

        explanation = cls._build_explanation(
            top_crop, features, bundle.get("crop_profiles", {}), bundle.get("feature_importances", {})
        )
        data_sources = payload.get("data_sources") or {c: "manual" for c in FEATURE_COLUMNS}
        metadata = bundle.get("metadata", {})

        result = {
            "recommended_crop": top_crop,
            "confidence": confidence,
            "alternatives": alternatives,
            "input_data": features,
            "data_sources": data_sources,
            "suitability_explanation": explanation,
            "feature_importances": bundle.get("feature_importances", {}),
            "model_metadata": metadata,
            "disclaimer": (
                "Model confidence indicates statistical similarity to training samples, NOT a guarantee of crop yield or field success. "
                + (
                    "Trained on synthetic development fallback data (not scientifically validated)."
                    if not metadata.get("scientifically_validated", False)
                    else "Verify against local soil lab tests and regional extension guidelines."
                )
            ),
        }

        if save_history and session is not None:
            record = CropRecommendation(
                input_data=features,
                data_sources=data_sources,
                predicted_crop=top_crop,
                confidence=confidence,
                alternatives=alternatives,
                model_metadata=metadata,
            )
            session.add(record)
            session.flush()
            result["recommendation_id"] = record.id

        return result

    @staticmethod
    def _build_explanation(crop: str, features: dict, profiles: dict, importances: dict) -> list[str]:
        crop_prof = profiles.get(crop, {})
        notes = []
        top_features = sorted(importances.items(), key=lambda x: x[1], reverse=True)[:4]
        for col, _imp in top_features:
            val = features[col]
            stat = crop_prof.get(col)
            if stat:
                notes.append(
                    f"{col}: input {val} aligns near training profile mean {stat['mean']} (range {stat['min']}–{stat['max']})."
                )
        if not notes:
            notes.append(f"Random Forest classifier selected {crop} based on combined NPK, climate, and pH profile.")
        return notes

    @staticmethod
    def list_history(session: Session, limit: int = 20) -> list[dict]:
        rows = (
            session.query(CropRecommendation)
            .order_by(CropRecommendation.timestamp.desc())
            .limit(limit)
            .all()
        )
        return [r.to_dict() for r in rows]
