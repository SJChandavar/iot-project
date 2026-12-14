"""SQLAlchemy ORM models for Smart Agriculture Advisor."""

from datetime import datetime, timezone
from config import Config
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from database import Base


def utc_now() -> datetime:
    """Return current UTC datetime without tzinfo for consistent SQLite storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def format_iso_utc(dt: datetime | None) -> str | None:
    """Serialize a UTC datetime as an ISO-8601 string with Z suffix."""
    if dt is None:
        return None
    return dt.isoformat() + "Z"


class Device(Base):
    """Represents a physical or simulated IoT controller (e.g., NodeMCU ESP8266)."""

    __tablename__ = "devices"

    device_id = Column(String(64), primary_key=True)
    name = Column(String(120), nullable=False)
    location = Column(String(120), nullable=False, default="Unassigned")
    device_type = Column(String(64), nullable=False, default="NodeMCU V3 (ESP8266)")
    status = Column(String(32), nullable=False, default="offline")
    operating_mode = Column(String(32), nullable=False, default="SIMULATION")
    firmware_version = Column(String(40), nullable=False, default="unflashed")
    auth_token = Column(String(128), nullable=False)
    last_seen = Column(DateTime, nullable=True)
    metadata_json = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, nullable=False, default=utc_now)

    sensors = relationship("Sensor", back_populates="device", lazy="selectin")

    def to_dict(self, include_token: bool = False) -> dict:
        data = {
            "device_id": self.device_id,
            "name": self.name,
            "location": self.location,
            "device_type": self.device_type,
            "status": self.status,
            "operating_mode": self.operating_mode,
            "firmware_version": self.firmware_version,
            "last_seen": format_iso_utc(self.last_seen),
            "metadata": self.metadata_json or {},
            "sensor_count": len(self.sensors) if self.sensors is not None else 0,
            "sensors": [s.sensor_id for s in (self.sensors or [])],
            "created_at": format_iso_utc(self.created_at),
        }
        if include_token:
            data["auth_token"] = self.auth_token
        return data


class Sensor(Base):
    """Central Sensor Registry entry supporting arbitrary future sensor types."""

    __tablename__ = "sensors"

    sensor_id = Column(String(64), primary_key=True)
    catalog_key = Column(String(64), nullable=True)
    name = Column(String(120), nullable=False)
    category = Column(String(40), nullable=False)  # soil, weather, water, automation, advanced
    role = Column(String(24), nullable=False, default="sensor")  # sensor | actuator
    measurement_type = Column(String(64), nullable=False)
    unit = Column(String(32), nullable=False)
    device_id = Column(String(64), ForeignKey("devices.device_id"), nullable=True)
    interface = Column(String(32), nullable=False, default="GPIO")
    pin_config = Column(JSON, nullable=False, default=dict)
    configuration = Column(JSON, nullable=False, default=dict)
    enabled = Column(Boolean, nullable=False, default=True)
    status = Column(String(32), nullable=False, default="NOT CONFIGURED")
    data_source = Column(String(32), nullable=False, default="none")
    current_value = Column(Float, nullable=True)
    current_raw_value = Column(Float, nullable=True)
    current_text_value = Column(String(64), nullable=True)
    last_updated = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utc_now)

    device = relationship("Device", back_populates="sensors")

    def to_dict(self, stale_seconds: int = Config.SENSOR_STALE_SECONDS) -> dict:
        cfg = self.configuration or {}
        cal = cfg.get("calibration") or {}
        raw_dry = cal.get("raw_dry")
        raw_wet = cal.get("raw_wet")
        has_two_point_cal = False
        if raw_dry is not None and raw_wet is not None:
            try:
                has_two_point_cal = float(raw_dry) != float(raw_wet)
            except (TypeError, ValueError):
                has_two_point_cal = False

        # Soil moisture calibration status: uncalibrated hardware readings must not expose fabricated %
        requires_cal = self.measurement_type == "soil_moisture"
        is_calibrated = has_two_point_cal if requires_cal else True

        effective_numeric = self.current_value
        if requires_cal and self.data_source == "hardware" and not is_calibrated:
            effective_numeric = None

        if self.unit == "boolean" and effective_numeric is not None:
            display_val = bool(round(effective_numeric))
        elif self.current_text_value is not None and effective_numeric is None:
            display_val = self.current_text_value
        else:
            display_val = effective_numeric

        now = utc_now()
        age_seconds = (
            round((now - self.last_updated).total_seconds(), 1)
            if self.last_updated is not None
            else None
        )
        is_stale = False
        if self.data_source == "hardware" or self.status == "DISCONNECTED":
            if age_seconds is None or age_seconds > stale_seconds or self.status == "DISCONNECTED":
                is_stale = True

        rain_status = None
        if self.measurement_type == "rain_detected":
            if is_stale:
                rain_status = {"state": "SENSOR OFFLINE", "color": "grey", "rain_detected": None}
            elif display_val is None:
                rain_status = {"state": "DATA UNAVAILABLE", "color": "grey", "rain_detected": None}
            elif display_val is True:
                rain_status = {"state": "RAIN DETECTED", "color": "yellow", "rain_detected": True}
            else:
                rain_status = {"state": "NO RAIN", "color": "green", "rain_detected": False}

        return {
            "sensor_id": self.sensor_id,
            "catalog_key": self.catalog_key,
            "name": self.name,
            "category": self.category,
            "role": self.role,
            "measurement": self.measurement_type,
            "measurement_type": self.measurement_type,
            "unit": self.unit,
            "device_id": self.device_id,
            "interface": self.interface,
            "pin_config": self.pin_config or {},
            "configuration": cfg,
            "description": cfg.get("description", ""),
            "display": cfg.get("display", {}),
            "thresholds": cfg.get("thresholds", {}),
            "calibration": cal,
            "is_calibrated": is_calibrated,
            "calibration_status": "calibrated" if is_calibrated else "not_calibrated",
            "simulation": cfg.get("simulation", {}),
            "enabled": self.enabled,
            "status": self.status,
            "data_source": self.data_source,
            "current_value": display_val,
            "numeric_value": effective_numeric,
            "current_raw_value": self.current_raw_value,
            "is_stale": is_stale,
            "stale_after_seconds": stale_seconds,
            "age_seconds": age_seconds,
            "server_time": format_iso_utc(now),
            "rain_status": rain_status,
            "last_updated": format_iso_utc(self.last_updated),
            "created_at": format_iso_utc(self.created_at),
        }


class SensorReading(Base):
    """Time-series telemetry record decoupled from specific sensor types."""

    __tablename__ = "sensor_readings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sensor_id = Column(String(64), ForeignKey("sensors.sensor_id"), nullable=False)
    device_id = Column(String(64), ForeignKey("devices.device_id"), nullable=True)
    value = Column(Float, nullable=True)
    raw_value = Column(Float, nullable=True)
    text_value = Column(String(64), nullable=True)
    unit = Column(String(32), nullable=False)
    timestamp = Column(DateTime, nullable=False, default=utc_now)
    data_source = Column(String(32), nullable=False, default="simulated")
    quality_status = Column(String(32), nullable=False, default="valid")

    __table_args__ = (
        Index("ix_readings_sensor_ts", "sensor_id", "timestamp"),
        Index("ix_readings_device_ts", "device_id", "timestamp"),
    )

    def to_dict(self) -> dict:
        if self.unit == "boolean" and self.value is not None:
            val = bool(round(self.value))
        elif self.text_value is not None and self.value is None:
            val = self.text_value
        else:
            val = self.value
        return {
            "id": self.id,
            "sensor_id": self.sensor_id,
            "device_id": self.device_id,
            "value": val,
            "numeric_value": self.value,
            "raw_value": self.raw_value,
            "unit": self.unit,
            "timestamp": format_iso_utc(self.timestamp),
            "data_source": self.data_source,
            "quality_status": self.quality_status,
        }


class Alert(Base):
    """System, device, and agronomic threshold alerts."""

    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    sensor_id = Column(String(64), nullable=True, index=True)
    device_id = Column(String(64), nullable=True)
    alert_type = Column(String(64), nullable=False)
    severity = Column(String(24), nullable=False)  # Critical | Warning | Information
    message = Column(Text, nullable=False)
    value_snapshot = Column(String(64), nullable=True)
    timestamp = Column(DateTime, nullable=False, default=utc_now, index=True)
    acknowledged = Column(Boolean, nullable=False, default=False)
    acknowledged_at = Column(DateTime, nullable=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "sensor_id": self.sensor_id,
            "device_id": self.device_id,
            "alert_type": self.alert_type,
            "severity": self.severity,
            "message": self.message,
            "value_snapshot": self.value_snapshot,
            "timestamp": format_iso_utc(self.timestamp),
            "acknowledged": self.acknowledged,
            "acknowledged_at": format_iso_utc(self.acknowledged_at),
        }


class CropRecommendation(Base):
    """Audit log of AI crop recommendations and input provenance."""

    __tablename__ = "crop_recommendations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    input_data = Column(JSON, nullable=False)
    data_sources = Column(JSON, nullable=False, default=dict)
    predicted_crop = Column(String(80), nullable=False)
    confidence = Column(Float, nullable=False)
    alternatives = Column(JSON, nullable=False, default=list)
    model_metadata = Column(JSON, nullable=False, default=dict)
    timestamp = Column(DateTime, nullable=False, default=utc_now)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "input_data": self.input_data,
            "data_sources": self.data_sources or {},
            "predicted_crop": self.predicted_crop,
            "confidence": self.confidence,
            "alternatives": self.alternatives or [],
            "model_metadata": self.model_metadata or {},
            "timestamp": format_iso_utc(self.timestamp),
        }


class SystemSetting(Base):
    """Key-value configuration persisted in SQLite."""

    __tablename__ = "system_settings"

    key = Column(String(64), primary_key=True)
    value = Column(JSON, nullable=False)
    updated_at = Column(DateTime, nullable=False, default=utc_now)
