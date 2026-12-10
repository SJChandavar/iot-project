"""Central Sensor Registry service for schema validation and catalog mapping."""

import re
from services.sensor_catalog import CATEGORIES, SENSOR_CATALOG, get_catalog_item

VALID_CATEGORIES = set(CATEGORIES.keys())
VALID_STATUSES = {
    "CONNECTED",
    "SIMULATED",
    "PLANNED",
    "NOT CONFIGURED",
    "DISCONNECTED",
}
VALID_DATA_SOURCES = {"hardware", "simulated", "manual", "none"}
VALID_INTERFACES = {"ADC", "GPIO", "I2C", "UART", "RS485", "OneWire", "SPI", "PWM", "Digital", "HTTP"}

UNIT_ALIASES = {
    "°c": "C",
    "degc": "C",
    "celsius": "C",
    "c": "C",
    "°f": "F",
    "fahrenheit": "F",
    "%": "%",
    "percent": "%",
    "rh": "%",
    "bool": "boolean",
    "boolean": "boolean",
    "ph": "pH",
    "lux": "lux",
    "lx": "lux",
    "l/min": "L/min",
    "lpm": "L/min",
    "ppm": "ppm",
    "mg/kg": "mg/kg",
    "ms/cm": "mS/cm",
    "mg/l": "mg/L",
    "hpa": "hPa",
    "ntu": "NTU",
    "km/h": "km/h",
    "deg": "deg",
    "uvi": "UVI",
    "v": "V",
    "index": "index",
    "score": "score",
    "coords": "coords",
}


class SensorRegistry:
    """Validates and normalizes sensor definitions against supported schemas."""

    @staticmethod
    def normalize_unit(unit: str | None) -> str:
        if not unit:
            return ""
        cleaned = str(unit).strip()
        return UNIT_ALIASES.get(cleaned.lower(), cleaned)

    @staticmethod
    def validate_sensor_id(sensor_id: str) -> str:
        if not sensor_id or not isinstance(sensor_id, str):
            raise ValueError("sensor_id is required and must be a string.")
        cleaned = sensor_id.strip()
        if not re.match(r"^[a-zA-Z0-9_-]{2,64}$", cleaned):
            raise ValueError(
                "sensor_id must be 2-64 characters using letters, numbers, '_' or '-'."
            )
        return cleaned

    @classmethod
    def prepare_registration_payload(cls, payload: dict) -> dict:
        """Validate and enrich a sensor registration request."""
        if not isinstance(payload, dict):
            raise ValueError("Request body must be a JSON object.")

        sensor_id = cls.validate_sensor_id(payload.get("sensor_id", ""))
        catalog_key = payload.get("catalog_key")
        catalog_item = get_catalog_item(catalog_key) if catalog_key else None

        name = (payload.get("name") or (catalog_item["name"] if catalog_item else "")).strip()
        if not name:
            raise ValueError("name is required.")

        category = (
            payload.get("category")
            or (catalog_item["category"] if catalog_item else "")
        ).strip().lower()
        if category not in VALID_CATEGORIES:
            raise ValueError(
                f"category must be one of: {', '.join(sorted(VALID_CATEGORIES))}."
            )

        measurement_type = (
            payload.get("measurement_type")
            or payload.get("measurement")
            or (catalog_item["measurement_type"] if catalog_item else "")
        ).strip()
        if not measurement_type:
            raise ValueError("measurement_type is required.")

        unit = cls.normalize_unit(
            payload.get("unit") or (catalog_item["unit"] if catalog_item else "")
        )
        if not unit:
            raise ValueError("unit is required.")

        interface = (
            payload.get("interface")
            or (catalog_item["default_interface"] if catalog_item else "GPIO")
        ).strip()
        if interface not in VALID_INTERFACES:
            raise ValueError(
                f"interface must be one of: {', '.join(sorted(VALID_INTERFACES))}."
            )

        role = (
            payload.get("role")
            or (catalog_item["role"] if catalog_item else "sensor")
        ).strip().lower()
        if role not in {"sensor", "actuator"}:
            role = "sensor"

        pin_config = payload.get("pin_config") or {}
        if isinstance(pin_config, str):
            pin_config = {"pin": pin_config}
        elif not isinstance(pin_config, dict):
            raise ValueError("pin_config must be an object or string.")
        if not pin_config and catalog_item:
            pin_config = {"pin": catalog_item["default_pin"]}

        thresholds = payload.get("thresholds") or (
            dict(catalog_item["default_thresholds"]) if catalog_item else {}
        )
        calibration = payload.get("calibration") or (
            dict(catalog_item["calibration_defaults"]) if catalog_item else {}
        )
        simulation_cfg = payload.get("simulation") or {}
        if not simulation_cfg and catalog_item and catalog_item.get("simulation_profile"):
            simulation_cfg = {
                "enabled": False,
                **catalog_item["simulation_profile"],
            }

        widget_type = payload.get("widget_type") or (
            catalog_item["widget_type"] if catalog_item else "numeric"
        )
        display_cfg = payload.get("display") or {
            "widget_type": widget_type,
            "order": payload.get("widget_order", 100),
            "show_on_dashboard": True,
        }

        configuration = payload.get("configuration") or {}
        if not isinstance(configuration, dict):
            raise ValueError("configuration must be a JSON object.")

        merged_cfg = {
            "description": payload.get("description")
            or (catalog_item["purpose"] if catalog_item else ""),
            "display": {**display_cfg, **configuration.get("display", {})},
            "thresholds": {**thresholds, **configuration.get("thresholds", {})},
            "calibration": {**calibration, **configuration.get("calibration", {})},
            "simulation": {**simulation_cfg, **configuration.get("simulation", {})},
        }

        # Never falsely mark newly registered hardware as CONNECTED before data arrives.
        requested_status = payload.get("status", "NOT CONFIGURED")
        if requested_status not in VALID_STATUSES:
            requested_status = "NOT CONFIGURED"
        if requested_status == "CONNECTED":
            requested_status = "NOT CONFIGURED"

        data_source = payload.get("data_source", "none")
        if data_source not in VALID_DATA_SOURCES:
            data_source = "none"
        if data_source == "hardware" and requested_status != "CONNECTED":
            data_source = "none"

        return {
            "sensor_id": sensor_id,
            "catalog_key": catalog_key,
            "name": name,
            "category": category,
            "role": role,
            "measurement_type": measurement_type,
            "unit": unit,
            "device_id": payload.get("device_id"),
            "interface": interface,
            "pin_config": pin_config,
            "configuration": merged_cfg,
            "enabled": bool(payload.get("enabled", True)),
            "status": requested_status,
            "data_source": data_source,
        }

    @classmethod
    def get_catalog_with_status(cls, registered_sensors: list) -> list[dict]:
        """Combine static Future Expansion catalogue with live database status."""
        by_catalog_key = {}
        by_measurement = {}
        for sensor in registered_sensors:
            if sensor.catalog_key:
                by_catalog_key.setdefault(sensor.catalog_key, []).append(sensor)
            by_measurement.setdefault(sensor.measurement_type, []).append(sensor)

        enriched = []
        for item in SENSOR_CATALOG:
            matches = by_catalog_key.get(item["catalog_key"], [])
            if not matches and item["purchased_initially"]:
                matches = [
                    s
                    for s in by_measurement.get(item["measurement_type"], [])
                    if s.catalog_key == item["catalog_key"]
                ]

            if matches:
                # Pick highest-priority status among registered instances
                priority = {
                    "CONNECTED": 5,
                    "SIMULATED": 4,
                    "DISCONNECTED": 3,
                    "NOT CONFIGURED": 2,
                    "PLANNED": 1,
                }
                primary = max(matches, key=lambda s: priority.get(s.status, 0))
                integration_status = primary.status
                registered_ids = [s.sensor_id for s in matches]
            else:
                integration_status = "PLANNED"
                registered_ids = []

            enriched.append(
                {
                    **item,
                    "integration_status": integration_status,
                    "registered_sensor_ids": registered_ids,
                }
            )
        return enriched
