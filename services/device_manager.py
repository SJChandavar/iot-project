"""Device management and authentication service for NodeMCU ESP8266 / ESP32 controllers."""

import secrets
from sqlalchemy.orm import Session

from models import Device, Sensor, utc_now

VALID_OPERATING_MODES = {"SIMULATION", "HARDWARE", "OFFLINE"}


class DeviceManager:
    """Manages IoT devices, operating modes, and authentication tokens."""

    @staticmethod
    def list_devices(session: Session, include_tokens: bool = False) -> list[dict]:
        devices = session.query(Device).order_by(Device.device_id.asc()).all()
        return [d.to_dict(include_token=include_tokens) for d in devices]

    @staticmethod
    def get_device(
        session: Session, device_id: str, include_token: bool = False
    ) -> dict | None:
        device = session.get(Device, device_id)
        if not device:
            return None
        payload = device.to_dict(include_token=include_token)
        sensors = (
            session.query(Sensor)
            .filter(Sensor.device_id == device_id)
            .order_by(Sensor.sensor_id.asc())
            .all()
        )
        payload["sensor_details"] = [s.to_dict() for s in sensors]
        return payload

    @staticmethod
    def register_device(session: Session, data: dict) -> dict:
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object.")
        device_id = (data.get("device_id") or "").strip()
        name = (data.get("name") or "").strip()
        if not device_id or not name:
            raise ValueError("device_id and name are required.")

        existing = session.get(Device, device_id)
        if existing:
            raise ValueError(f"Device '{device_id}' already exists.")

        mode = (data.get("operating_mode") or "OFFLINE").strip().upper()
        if mode not in VALID_OPERATING_MODES:
            raise ValueError(
                f"operating_mode must be one of {', '.join(sorted(VALID_OPERATING_MODES))}."
            )

        token = (data.get("auth_token") or "").strip() or f"{device_id.lower()}-{secrets.token_hex(8)}"
        status = "simulated" if mode == "SIMULATION" else "offline"

        device = Device(
            device_id=device_id,
            name=name,
            location=(data.get("location") or "Field Plot").strip(),
            device_type=(data.get("device_type") or "NodeMCU V3 (ESP8266)").strip(),
            status=status,
            operating_mode=mode,
            firmware_version=(data.get("firmware_version") or "pending").strip(),
            auth_token=token,
            metadata_json=data.get("metadata") or {},
        )
        session.add(device)
        session.flush()
        return device.to_dict(include_token=True)

    @staticmethod
    def update_device_mode(session: Session, device_id: str, mode: str) -> dict:
        device = session.get(Device, device_id)
        if not device:
            raise LookupError(f"Device '{device_id}' not found.")
        normalized = (mode or "").strip().upper()
        if normalized not in VALID_OPERATING_MODES:
            raise ValueError(
                f"operating_mode must be one of {', '.join(sorted(VALID_OPERATING_MODES))}."
            )
        device.operating_mode = normalized
        if normalized == "OFFLINE":
            device.status = "offline"
        elif normalized == "SIMULATION":
            device.status = "simulated"
        else:
            device.status = "pending"
        session.flush()
        return device.to_dict(include_token=False)

    @staticmethod
    def rotate_token(session: Session, device_id: str) -> dict:
        device = session.get(Device, device_id)
        if not device:
            raise LookupError(f"Device '{device_id}' not found.")
        device.auth_token = f"{device_id.lower()}-{secrets.token_hex(12)}"
        session.flush()
        return device.to_dict(include_token=True)

    @staticmethod
    def authenticate_device(
        session: Session, device_id: str, provided_token: str | None, require_auth: bool = True
    ) -> Device:
        device = session.get(Device, device_id)
        if not device:
            raise LookupError(f"Device '{device_id}' is not registered.")
        if require_auth:
            if not provided_token or provided_token != device.auth_token:
                raise PermissionError(
                    f"Invalid or missing device authentication token for '{device_id}'."
                )
        return device

    @staticmethod
    def touch_device(session: Session, device: Device, mode: str | None = None):
        device.last_seen = utc_now()
        if mode == "simulated":
            device.status = "simulated"
        else:
            device.status = "online"
