"""SensorManager service: CRUD, configuration, calibration, and widget ordering."""

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from models import Device, Sensor
from services.sensor_registry import SensorRegistry, VALID_STATUSES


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
                cfg[section] = existing_section
        if "configuration" in updates and isinstance(updates["configuration"], dict):
            for k, v in updates["configuration"].items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    merged = dict(cfg[k])
                    merged.update(v)
                    cfg[k] = merged
                else:
                    cfg[k] = v

        sensor.configuration = cfg
        flag_modified(sensor, "configuration")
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
