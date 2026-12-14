"""SensorManager service: CRUD, configuration, calibration, and widget ordering."""

import math
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from models import Device, Sensor
from services.sensor_registry import SensorRegistry, VALID_STATUSES


def _validate_calibration(cal: dict) -> dict:
    """Validate two-point ADC calibration parameters and prevent division by zero."""
    cleaned = dict(cal)
    has_dry = "raw_dry" in cleaned and cleaned["raw_dry"] is not None and cleaned["raw_dry"] != ""
    has_wet = "raw_wet" in cleaned and cleaned["raw_wet"] is not None and cleaned["raw_wet"] != ""

    if not has_dry and not has_wet:
        if "raw_dry" in cleaned:
            cleaned["raw_dry"] = None
        if "raw_wet" in cleaned:
            cleaned["raw_wet"] = None
        return cleaned

    if has_dry != has_wet:
        raise ValueError("Both raw_dry and raw_wet reference values must be provided together (or both cleared to null).")

    try:
        dry_val = float(cleaned["raw_dry"])
        wet_val = float(cleaned["raw_wet"])
    except (TypeError, ValueError) as exc:
        raise ValueError("raw_dry and raw_wet must be valid numbers.") from exc

    if not (math.isfinite(dry_val) and math.isfinite(wet_val)):
        raise ValueError("raw_dry and raw_wet must be finite numbers.")
    if dry_val < 0 or wet_val < 0 or dry_val > 65535 or wet_val > 65535:
        raise ValueError("raw_dry and raw_wet must be between 0 and 65535.")
    if dry_val == wet_val:
        raise ValueError("raw_dry and raw_wet cannot be equal (division by zero).")

    cleaned["raw_dry"] = dry_val
    cleaned["raw_wet"] = wet_val
    return cleaned


class SensorManager:
    """High-level management of registered sensors."""

    @staticmethod
    def list_sensors(
        session: Session,
        category: str | None = None,
        enabled_only: bool = False,
        device_id: str | None = None,
    ) -> list[dict]:
        query = session.query(Sensor)
        if category and category != "all":
            query = query.filter(Sensor.category == category)
        if enabled_only:
            query = query.filter(Sensor.enabled.is_(True))
        if device_id:
            query = query.filter(Sensor.device_id == device_id)

        sensors = query.all()
        sensors.sort(
            key=lambda s: (
                int((s.configuration or {}).get("display", {}).get("order", 100)),
                s.sensor_id,
            )
        )
        return [s.to_dict() for s in sensors]

    @staticmethod
    def get_sensor(session: Session, sensor_id: str) -> dict | None:
        sensor = session.get(Sensor, sensor_id)
        return sensor.to_dict() if sensor else None

    @staticmethod
    def register_sensor(session: Session, payload: dict) -> dict:
        prepared = SensorRegistry.prepare_registration_payload(payload)
        if session.get(Sensor, prepared["sensor_id"]):
            raise ValueError(f"Sensor '{prepared['sensor_id']}' already exists.")

        device_id = prepared.get("device_id")
        if device_id:
            if not session.get(Device, device_id):
                raise LookupError(f"Assigned device '{device_id}' does not exist.")

        sensor = Sensor(**prepared)
        session.add(sensor)
        session.flush()
        return sensor.to_dict()

    @staticmethod
    def update_sensor_config(session: Session, sensor_id: str, updates: dict) -> dict:
        sensor = session.get(Sensor, sensor_id)
        if not sensor:
            raise LookupError(f"Sensor '{sensor_id}' not found.")
        if not isinstance(updates, dict):
            raise ValueError("Update payload must be a JSON object.")

        if "name" in updates and str(updates["name"]).strip():
            sensor.name = str(updates["name"]).strip()
        if "device_id" in updates:
            dev_id = updates["device_id"]
            if dev_id and not session.get(Device, dev_id):
                raise LookupError(f"Device '{dev_id}' does not exist.")
            sensor.device_id = dev_id
        if "interface" in updates and updates["interface"]:
            sensor.interface = str(updates["interface"]).strip()
        if "pin_config" in updates:
            pin_cfg = updates["pin_config"]
            if isinstance(pin_cfg, str):
                pin_cfg = {"pin": pin_cfg}
            if isinstance(pin_cfg, dict):
                sensor.pin_config = pin_cfg
                flag_modified(sensor, "pin_config")
        if "unit" in updates and updates["unit"]:
            sensor.unit = SensorRegistry.normalize_unit(updates["unit"])
        if "enabled" in updates:
            sensor.enabled = bool(updates["enabled"])
        if "status" in updates and updates["status"] in VALID_STATUSES:
            # Do not allow manually forcing CONNECTED without actual data
            if updates["status"] != "CONNECTED":
                sensor.status = updates["status"]

        cfg = dict(sensor.configuration or {})
        for section in ("display", "thresholds", "calibration", "simulation"):
            if section in updates and isinstance(updates[section], dict):
                existing_section = dict(cfg.get(section) or {})
                existing_section.update(updates[section])
                if section == "calibration":
                    existing_section = _validate_calibration(existing_section)
                cfg[section] = existing_section
        if "configuration" in updates and isinstance(updates["configuration"], dict):
            for k, v in updates["configuration"].items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    merged = dict(cfg[k])
                    merged.update(v)
                    if k == "calibration":
                        merged = _validate_calibration(merged)
                    cfg[k] = merged
                else:
                    cfg[k] = _validate_calibration(v) if (k == "calibration" and isinstance(v, dict)) else v

        sensor.configuration = cfg
        flag_modified(sensor, "configuration")

        # Recalculate current moisture % from latest hardware raw ADC if calibration changed
        if sensor.measurement_type == "soil_moisture" and ("calibration" in updates or (
            isinstance(updates.get("configuration"), dict) and "calibration" in updates["configuration"]
        )):
            cal = cfg.get("calibration") or {}
            raw_dry = cal.get("raw_dry")
            raw_wet = cal.get("raw_wet")
            if raw_dry is not None and raw_wet is not None and float(raw_dry) != float(raw_wet):
                if sensor.current_raw_value is not None:
                    pct = ((float(raw_dry) - float(sensor.current_raw_value)) / (float(raw_dry) - float(raw_wet))) * 100.0
                    sensor.current_value = round(max(0.0, min(100.0, pct)), 2)
            elif sensor.data_source == "hardware":
                sensor.current_value = None

        session.flush()
        return sensor.to_dict()

    @staticmethod
    def set_enabled(session: Session, sensor_id: str, enabled: bool) -> dict:
        sensor = session.get(Sensor, sensor_id)
        if not sensor:
            raise LookupError(f"Sensor '{sensor_id}' not found.")
        sensor.enabled = bool(enabled)
        if not enabled and sensor.status == "CONNECTED":
            sensor.status = "DISCONNECTED"
        session.flush()
        return sensor.to_dict()

    @staticmethod
    def reorder_widgets(session: Session, ordered_sensor_ids: list[str]) -> list[dict]:
        """Persist dashboard widget order from an ordered list of sensor IDs."""
        for idx, sid in enumerate(ordered_sensor_ids):
            sensor = session.get(Sensor, sid)
            if not sensor:
                continue
            cfg = dict(sensor.configuration or {})
            display = dict(cfg.get("display") or {})
            display["order"] = idx + 1
            cfg["display"] = display
            sensor.configuration = cfg
            flag_modified(sensor, "configuration")
        session.flush()
        return SensorManager.list_sensors(session)
