"""AI Crop Recommendation service using trained Random Forest model."""

import os
import pickle
import pandas as pd
from sqlalchemy.orm import Session

from config import Config
from ml.train_model import FEATURE_COLUMNS, train_and_save_model
from models import CropRecommendation, Device, Sensor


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
    def _get_sensor_context(cls, session: Session | None) -> tuple[dict | None, dict | None, str | None]:
        """Inspect active soil moisture, rain detection, and device location without inventing data."""
        if session is None:
            return None, None, None

        sensors = session.query(Sensor).filter(Sensor.enabled.is_(True)).all()
        by_type = {}
        for s in sensors:
            existing = by_type.get(s.measurement_type)
            if not existing or (existing.data_source != "hardware" and s.data_source == "hardware"):
                by_type[s.measurement_type] = s

        soil_ctx = None
        soil_sensor = by_type.get("soil_moisture")
        if soil_sensor:
            s_dict = soil_sensor.to_dict()
            calibrated = bool(s_dict["is_calibrated"])
            val_pct = s_dict["numeric_value"] if calibrated else None
            raw_val = s_dict["current_raw_value"]
            if calibrated and val_pct is not None:
                note = f"Calibrated soil moisture: {val_pct:.1f}% ({s_dict['data_source'].upper()}, raw ADC: {raw_val})."
            elif raw_val is not None:
                note = (
                    f"Soil moisture sensor is not calibrated (raw ADC: {raw_val}). "
                    "Recommendation has limited soil-moisture information."
                )
            else:
                note = "Soil moisture sensor is not calibrated and no reading is available. Recommendation has limited soil-moisture information."
            soil_ctx = {
                "sensor_id": soil_sensor.sensor_id,
                "sensor_name": soil_sensor.name,
                "calibrated": calibrated,
                "value_pct": round(float(val_pct), 2) if val_pct is not None else None,
                "raw_value": raw_val,
                "data_source": s_dict["data_source"],
                "limited_info": not calibrated or val_pct is None,
                "note": note,
            }

        rain_ctx = None
        rain_sensor = by_type.get("rain_detected")
        if rain_sensor and rain_sensor.current_value is not None:
            rain_ctx = {
                "detected": bool(round(rain_sensor.current_value)),
                "source": rain_sensor.data_source,
                "note": "FC-37 reports surface wet/dry status only, not rainfall depth in mm.",
            }

        primary_device = session.get(Device, "ESP32_01")
        location = primary_device.location if primary_device else None
        return soil_ctx, rain_ctx, location

    @classmethod
    def get_prefill_from_sensors(cls, session: Session) -> dict:
        """Prefill only fields backed by registered enabled sensors; never invent NPK/rainfall."""
        sensors = session.query(Sensor).filter(Sensor.enabled.is_(True)).all()
        by_type = {}
        for s in sensors:
            if s.current_value is not None and s.data_source in {"hardware", "simulated"}:
                existing = by_type.get(s.measurement_type)
                if not existing or (existing.data_source != "hardware" and s.data_source == "hardware"):
                    by_type[s.measurement_type] = s

        prefill = {
            "N": {"value": None, "source": "manual_required", "sensor_id": None, "note": "Resistive soil moisture does not measure Nitrogen. Connect an NPK sensor or enter manually."},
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

        soil_ctx, rain_ctx, location = cls._get_sensor_context(session)
        return {
            "fields": prefill,
            "rain_context": rain_ctx,
            "soil_moisture_context": soil_ctx,
            "location": location,
        }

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

        soil_ctx, rain_ctx, default_loc = cls._get_sensor_context(session)
        soil_type = (payload.get("soil_type") or "").strip() or None
        season = (payload.get("season") or "").strip() or None
        location = (payload.get("location") or "").strip() or default_loc

        if payload.get("soil_moisture") not in (None, ""):
            try:
                sm_val = float(payload["soil_moisture"])
                soil_ctx = {
                    "sensor_id": soil_ctx["sensor_id"] if soil_ctx else "manual",
                    "calibrated": True,
                    "value_pct": round(sm_val, 2),
                    "raw_value": soil_ctx.get("raw_value") if soil_ctx else None,
                    "data_source": "manual",
                    "limited_info": False,
                    "note": f"Soil moisture provided: {sm_val:.1f}%.",
                }
            except (TypeError, ValueError):
                pass

        if soil_ctx is None:
            soil_ctx = {
                "sensor_id": None,
                "calibrated": False,
                "value_pct": None,
                "raw_value": None,
                "data_source": "none",
                "limited_info": True,
                "note": "No calibrated soil moisture reading available. Recommendation has limited soil-moisture information.",
            }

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
            top_crop,
            features,
            bundle.get("crop_profiles", {}),
            bundle.get("feature_importances", {}),
            soil_ctx=soil_ctx,
            rain_ctx=rain_ctx,
            soil_type=soil_type,
            season=season,
            location=location,
        )
        suggestions = cls._build_suggestions(
            top_crop,
            features,
            soil_ctx=soil_ctx,
            rain_ctx=rain_ctx,
            soil_type=soil_type,
            season=season,
        )
        env_conditions = {
            "temperature_c": features["temperature"],
            "humidity_pct": features["humidity"],
            "soil_ph": features["ph"],
            "rainfall_mm": features["rainfall"],
            "npk": {"N": features["N"], "P": features["P"], "K": features["K"]},
            "soil_moisture_pct": soil_ctx.get("value_pct"),
            "soil_moisture_raw_adc": soil_ctx.get("raw_value"),
            "soil_moisture_calibrated": soil_ctx.get("calibrated", False),
            "rain_detected": rain_ctx.get("detected") if rain_ctx else None,
            "soil_type": soil_type,
            "season": season,
            "location": location,
        }

        data_sources = payload.get("data_sources") or {c: "manual" for c in FEATURE_COLUMNS}
        metadata = bundle.get("metadata", {})

        result = {
            "recommended_crop": top_crop,
            "confidence": confidence,
            "suitability_score": confidence,
            "alternatives": alternatives,
            "input_data": features,
            "data_sources": data_sources,
            "soil_moisture_status": soil_ctx,
            "rain_context": rain_ctx,
            "environmental_conditions": env_conditions,
            "suitability_explanation": explanation,
            "agricultural_suggestions": suggestions,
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
                input_data={
                    **features,
                    **({"soil_type": soil_type} if soil_type else {}),
                    **({"season": season} if season else {}),
                    **({"location": location} if location else {}),
                },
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
    def _build_explanation(
        crop: str,
        features: dict,
        profiles: dict,
        importances: dict,
        *,
        soil_ctx: dict | None = None,
        rain_ctx: dict | None = None,
        soil_type: str | None = None,
        season: str | None = None,
        location: str | None = None,
    ) -> list[str]:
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
        if soil_ctx:
            if soil_ctx.get("limited_info"):
                notes.append(soil_ctx["note"])
            elif soil_ctx.get("value_pct") is not None:
                notes.append(f"Calibrated soil moisture reading is {soil_ctx['value_pct']:.1f}%.")
        if rain_ctx:
            notes.append(
                f"FC-37 surface rain sensor currently reports {'wet/rain detected' if rain_ctx.get('detected') else 'dry conditions'}."
            )
        if soil_type or season or location:
            ctx_parts = [p for p in (
                f"Soil type: {soil_type}" if soil_type else None,
                f"Season: {season}" if season else None,
                f"Location: {location}" if location else None,
            ) if p]
            notes.append("Field context considered: " + ", ".join(ctx_parts) + ".")
        if not notes:
            notes.append(f"Random Forest classifier selected {crop} based on combined NPK, climate, and pH profile.")
        return notes

    @staticmethod
    def _build_suggestions(
        crop: str,
        features: dict,
        *,
        soil_ctx: dict | None = None,
        rain_ctx: dict | None = None,
        soil_type: str | None = None,
        season: str | None = None,
    ) -> list[str]:
        suggestions = []
        if soil_ctx and soil_ctx.get("limited_info"):
            suggestions.append(
                "Calibrate the resistive soil moisture sensor (dry and wet soil raw ADC reference values) in Sensor Management so soil moisture % can inform future advisories."
            )
        elif soil_ctx and soil_ctx.get("value_pct") is not None:
            sm = soil_ctx["value_pct"]
            if sm < 30:
                suggestions.append(f"Current soil moisture ({sm:.1f}%) is dry; prepare pre-sowing irrigation before planting {crop}.")
            elif sm > 75:
                suggestions.append(f"Current soil moisture ({sm:.1f}%) is high; ensure field drainage before sowing {crop}.")

        if rain_ctx and rain_ctx.get("detected"):
            suggestions.append("Active surface wetness detected by FC-37; delay basal fertilizer application until heavy rain subsides to prevent runoff.")

        ph = features["ph"]
        if ph < 5.5:
            suggestions.append(f"Soil pH ({ph:.1f}) is acidic; verify with a soil lab test and consider liming if recommended for {crop}.")
        elif ph > 7.8:
            suggestions.append(f"Soil pH ({ph:.1f}) is alkaline; incorporate organic compost or gypsum based on local soil extension advice.")

        if soil_type:
            low_soil = soil_type.lower()
            if "sandy" in low_soil:
                suggestions.append("Sandy soil drains rapidly; split nitrogen applications and monitor root-zone moisture more frequently.")
            elif "clay" in low_soil or "black" in low_soil:
                suggestions.append(f"{soil_type} soil retains water well; avoid waterlogging by providing surface drainage channels.")

        if season:
            suggestions.append(f"Confirm local {season} sowing calendar and seed variety suitability for {crop} with regional agricultural guidelines.")

        if not suggestions:
            suggestions.append(f"Cross-check soil NPK test results and local sowing window before finalizing {crop} cultivation.")
        return suggestions

    @staticmethod
    def list_history(session: Session, limit: int = 20) -> list[dict]:
        rows = (
            session.query(CropRecommendation)
            .order_by(CropRecommendation.timestamp.desc())
            .limit(limit)
            .all()
        )
        return [r.to_dict() for r in rows]
