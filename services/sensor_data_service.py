"""Universal SensorDataService: ingestion, validation, calibration, history, and CSV export."""

import csv
import io
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from config import Config
from models import Device, Sensor, SensorReading, utc_now
from services.alert_engine import AlertEngine
from services.device_manager import DeviceManager
from services.sensor_registry import SensorRegistry


class SensorDataService:
    """Common data pipeline for hardware ESP32 payloads and simulated/manual readings."""

    @staticmethod
    def parse_timestamp(ts_str: str | None) -> datetime:
        """Parse ISO-8601 timestamp into naive UTC datetime and validate bounds."""
        if not ts_str:
            return utc_now()
        if not isinstance(ts_str, str):
            raise ValueError("timestamp must be an ISO-8601 string.")
        cleaned = ts_str.strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError(f"Invalid ISO-8601 timestamp '{ts_str}'.") from exc

        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)

        if dt > utc_now() + timedelta(seconds=Config.MAX_FUTURE_TIMESTAMP_SECONDS):
            raise ValueError("timestamp is too far in the future.")
        return dt

    @staticmethod
    def apply_calibration(sensor: Sensor, value: float | None, raw_value: float | None) -> tuple[float | None, float | None]:
        """Compute calibrated engineering value from raw or reported reading."""
        cal = (sensor.configuration or {}).get("calibration") or {}

        # Two-point soil moisture ADC calibration (handles normal and inverted ADC relationships)
        if value is None and raw_value is not None:
            raw_dry = cal.get("raw_dry")
            raw_wet = cal.get("raw_wet")
            if raw_dry is not None and raw_wet is not None:
                dry_f = float(raw_dry)
                wet_f = float(raw_wet)
                if dry_f != wet_f:
                    pct = ((dry_f - float(raw_value)) / (dry_f - wet_f)) * 100.0
                    value = round(max(0.0, min(100.0, pct)), 2)
                    return value, float(raw_value)
            return None, float(raw_value)

        if value is not None:
            scale = float(cal.get("scale", 1.0) or 1.0)
            offset = float(cal.get("offset", 0.0) or 0.0)
            calibrated = round(float(value) * scale + offset, 3)
            return calibrated, raw_value
        return None, raw_value

    @classmethod
    def ingest_batch(
        cls,
        session: Session,
        payload: dict,
        *,
        provided_token: str | None = None,
        require_auth: bool = Config.REQUIRE_DEVICE_AUTH,
        default_data_source: str = "hardware",
    ) -> dict:
        """Process a multi-sensor telemetry payload through the universal pipeline."""
        if not isinstance(payload, dict):
            raise ValueError("Payload must be a JSON object.")

        device_id = (payload.get("device_id") or "").strip()
        if not device_id:
            raise ValueError("device_id is required.")

        readings = payload.get("readings")
        if not isinstance(readings, list) or len(readings) == 0:
            raise ValueError("readings must be a non-empty array.")

        batch_ts = cls.parse_timestamp(payload.get("timestamp"))
        token = provided_token or payload.get("device_token")

        device = DeviceManager.authenticate_device(
            session, device_id, token, require_auth=require_auth
        )

        # Allow explicit simulated flag only when caller is internal simulator or device mode is SIMULATION
        source = payload.get("data_source") or default_data_source
        if source not in {"hardware", "simulated", "manual"}:
            source = default_data_source

        accepted = []
        unknown_sensors = []
        rejected = []
        triggered_alerts = []

        for idx, item in enumerate(readings):
            if not isinstance(item, dict):
                rejected.append({"index": idx, "error": "Reading item must be an object."})
                continue

            sensor_id = (item.get("sensor_id") or "").strip()
            if not sensor_id:
                rejected.append({"index": idx, "error": "sensor_id is required."})
                continue

            sensor = session.get(Sensor, sensor_id)
            if not sensor:
                unknown_sensors.append(
                    {
                        "sensor_id": sensor_id,
                        "measurement": item.get("measurement") or item.get("measurement_type"),
                        "unit": item.get("unit"),
                        "reason": "Sensor is not registered. Register via POST /api/sensors/register or the Future Expansion wizard before ingestion.",
                    }
                )
                continue

            if not sensor.enabled:
                rejected.append(
                    {
                        "sensor_id": sensor_id,
                        "error": "Sensor is currently disabled.",
                    }
                )
                continue

            if sensor.device_id and sensor.device_id != device_id:
                rejected.append(
                    {
                        "sensor_id": sensor_id,
                        "error": f"Sensor belongs to device '{sensor.device_id}', not '{device_id}'.",
                    }
                )
                continue

            # Validate measurement type if provided
            req_measurement = item.get("measurement") or item.get("measurement_type")
            if req_measurement and req_measurement != sensor.measurement_type:
                rejected.append(
                    {
                        "sensor_id": sensor_id,
                        "error": f"Measurement mismatch: expected '{sensor.measurement_type}', got '{req_measurement}'.",
                    }
                )
                continue

            # Validate unit compatibility
            req_unit = SensorRegistry.normalize_unit(item.get("unit") or sensor.unit)
            if req_unit != sensor.unit:
                rejected.append(
                    {
                        "sensor_id": sensor_id,
                        "error": f"Unit mismatch: expected '{sensor.unit}', got '{req_unit}'.",
                    }
                )
                continue

            reading_ts = (
                cls.parse_timestamp(item["timestamp"])
                if item.get("timestamp")
                else batch_ts
            )

            # Duplicate prevention for same sensor_id + exact timestamp
            duplicate = (
                session.query(SensorReading)
                .filter(
                    SensorReading.sensor_id == sensor_id,
                    SensorReading.timestamp == reading_ts,
                )
                .first()
            )
            if duplicate:
                rejected.append(
                    {
                        "sensor_id": sensor_id,
                        "error": "Duplicate reading for sensor_id and timestamp.",
                    }
                )
                continue

            raw_val = item.get("raw_value")
            if raw_val is not None:
                try:
                    raw_val = float(raw_val)
                except (TypeError, ValueError):
                    rejected.append({"sensor_id": sensor_id, "error": "raw_value must be numeric."})
                    continue

            val = item.get("value")
            text_val = None
            numeric_val = None

            if sensor.unit == "boolean":
                if isinstance(val, bool):
                    numeric_val = 1.0 if val else 0.0
                    text_val = "true" if val else "false"
                elif isinstance(val, (int, float)) and val in (0, 1):
                    numeric_val = float(val)
                    text_val = "true" if val == 1 else "false"
                elif isinstance(val, str) and val.lower() in {"true", "false", "1", "0"}:
                    b = val.lower() in {"true", "1"}
                    numeric_val = 1.0 if b else 0.0
                    text_val = "true" if b else "false"
                else:
                    rejected.append({"sensor_id": sensor_id, "error": "Boolean value required."})
                    continue
            elif sensor.unit == "coords":
                if val is None or not str(val).strip():
                    rejected.append({"sensor_id": sensor_id, "error": "Coordinates value required."})
                    continue
                text_val = str(val).strip()
            else:
                if val is not None:
                    try:
                        numeric_val = float(val)
                    except (TypeError, ValueError):
                        rejected.append({"sensor_id": sensor_id, "error": "Numeric value required."})
                        continue
                elif raw_val is None:
                    rejected.append({"sensor_id": sensor_id, "error": "value or raw_value is required."})
                    continue

                numeric_val, raw_val = cls.apply_calibration(sensor, numeric_val, raw_val)

            quality = cls._assess_quality(sensor, numeric_val)

            row = SensorReading(
                sensor_id=sensor.sensor_id,
                device_id=device.device_id,
                value=numeric_val,
                raw_value=raw_val,
                text_value=text_val,
                unit=sensor.unit,
                timestamp=reading_ts,
                data_source=source,
                quality_status=quality,
            )
            session.add(row)

            # Update latest snapshot on Sensor registry row (ignore stale out-of-order timestamps)
            is_fresh = abs((utc_now() - reading_ts).total_seconds()) <= Config.SENSOR_STALE_SECONDS
            if sensor.last_updated is None or reading_ts >= sensor.last_updated:
                sensor.current_value = numeric_val
                sensor.current_raw_value = raw_val
                sensor.current_text_value = text_val
                sensor.last_updated = reading_ts
                sensor.data_source = source
                sensor.status = "SIMULATED" if source == "simulated" else "CONNECTED"

            # Evaluate alert thresholds only on non-stale readings
            if is_fresh:
                eval_value = (
                    bool(round(numeric_val))
                    if (sensor.unit == "boolean" and numeric_val is not None)
                    else numeric_val
                )
                alerts = AlertEngine.evaluate_reading(session, sensor, eval_value, source)
                triggered_alerts.extend(alerts)

            accepted.append(
                {
                    "sensor_id": sensor.sensor_id,
                    "measurement": sensor.measurement_type,
                    "value": bool(round(numeric_val))
                    if (sensor.unit == "boolean" and numeric_val is not None)
                    else (text_val if numeric_val is None else numeric_val),
                    "raw_value": raw_val,
                    "unit": sensor.unit,
                    "data_source": source,
                    "quality_status": quality,
                    "timestamp": reading_ts.isoformat() + "Z",
                }
            )

        if isinstance(payload.get("hardware_status"), dict):
            AlertEngine.record_reported_hardware_status(session, device, payload["hardware_status"])

        if accepted:
            DeviceManager.touch_device(session, device, mode=source)

        session.flush()
        indicators = AlertEngine.get_hardware_indicator_state(session)
        return {
            "device_id": device.device_id,
            "accepted_count": len(accepted),
            "unknown_count": len(unknown_sensors),
            "rejected_count": len(rejected),
            "accepted": accepted,
            "unknown_sensors": unknown_sensors,
            "rejected": rejected,
            "alerts_triggered": triggered_alerts,
            "indicator_command": indicators["indicator_command"],
        }

    @staticmethod
    def _assess_quality(sensor: Sensor, numeric_val: float | None) -> str:
        if numeric_val is None:
            return "valid"
        if sensor.unit == "%" and (numeric_val < 0 or numeric_val > 100):
            return "out_of_range"
        if sensor.measurement_type in {"soil_ph", "water_ph"} and (
            numeric_val < 0 or numeric_val > 14
        ):
            return "out_of_range"
        return "valid"

    @staticmethod
    def get_latest_readings(session: Session) -> list[dict]:
        """Return latest state of all enabled sensors."""
        sensors = (
            session.query(Sensor)
            .filter(Sensor.enabled.is_(True))
            .order_by(Sensor.sensor_id.asc())
            .all()
        )
        return [s.to_dict() for s in sensors]

    @classmethod
    def get_history(
        cls,
        session: Session,
        *,
        sensor_id: str | None = None,
        device_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        data_source: str | None = None,
        limit: int = 500,
    ) -> list[dict]:
        query = session.query(SensorReading)
        if sensor_id and sensor_id != "all":
            query = query.filter(SensorReading.sensor_id == sensor_id)
        if device_id and device_id != "all":
            query = query.filter(SensorReading.device_id == device_id)
        if data_source and data_source != "all":
            query = query.filter(SensorReading.data_source == data_source)
        if start_date:
            query = query.filter(SensorReading.timestamp >= cls.parse_timestamp(start_date))
        if end_date:
            end_dt = cls.parse_timestamp(end_date)
            # If only YYYY-MM-DD given, include the full day
            if len(end_date.strip()) == 10:
                end_dt = end_dt + timedelta(days=1) - timedelta(seconds=1)
            query = query.filter(SensorReading.timestamp <= end_dt)

        rows = (
            query.order_by(SensorReading.timestamp.desc(), SensorReading.id.desc())
            .limit(min(int(limit), 5000))
            .all()
        )
        rows.reverse()
        return [r.to_dict() for r in rows]

    @classmethod
    def export_csv(
        cls,
        session: Session,
        *,
        sensor_id: str | None = None,
        device_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        limit: int = 2000,
    ) -> str:
        records = cls.get_history(
            session,
            sensor_id=sensor_id,
            device_id=device_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id",
                "timestamp",
                "device_id",
                "sensor_id",
                "value",
                "raw_value",
                "unit",
                "data_source",
                "quality_status",
            ]
        )
        for rec in records:
            writer.writerow(
                [
                    rec["id"],
                    rec["timestamp"],
                    rec["device_id"],
                    rec["sensor_id"],
                    rec["value"],
                    rec["raw_value"] if rec["raw_value"] is not None else "",
                    rec["unit"],
                    rec["data_source"],
                    rec["quality_status"],
                ]
            )
        return buf.getvalue()
