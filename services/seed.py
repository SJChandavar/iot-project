"""Initial database seeding for devices, purchased sensor profiles, and non-destructive metadata sync."""

from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from models import Device, Sensor, SensorReading
from services.sensor_catalog import get_catalog_item
from services.simulator import simulator

RESISTIVE_SOIL_DESCRIPTION = (
    "Resistive soil moisture sensor using an analog probe to estimate soil moisture. "
    "Raw ADC readings require calibration using dry and wet soil reference values."
)


def sync_hardware_metadata(session: Session) -> None:
    """Non-destructively update legacy ESP32/capacitive metadata on existing rows without touching history or readings."""
    dev = session.get(Device, "ESP32_01")
    if dev:
        if dev.device_type in (None, "", "ESP32 DevKit v1", "ESP32 DevKit"):
            dev.device_type = "NodeMCU V3 (ESP8266)"
        meta = dict(dev.metadata_json or {})
        notes = meta.get("notes", "")
        if "ESP32" in notes or "purchased hardware kit" in notes or not notes:
            meta["indicators"] = {
                "buzzer": "Not yet integrated",
                "rgb_red": "Not yet integrated",
                "rgb_green": "Not yet integrated",
                "rgb_blue": "Not yet integrated",
            }
            meta["notes"] = (
                "Primary NodeMCU V3 (ESP8266) field controller retaining device_id ESP32_01 "
                "for API/database compatibility. Pins: Soil AO->A0, DHT11->D2, FC-37 DO->D5."
            )
            dev.metadata_json = meta
            flag_modified(dev, "metadata_json")

    soil = session.get(Sensor, "soil_moisture_01")
    if soil:
        if soil.catalog_key == "capacitive_soil_moisture":
            soil.catalog_key = "resistive_soil_moisture"
        if soil.name in ("Soil Moisture Sensor (Capacitive v1.2)", "Capacitive Soil Moisture Sensor v1.2"):
            soil.name = "Resistive Soil Moisture Sensor"
        soil.interface = "ADC"
        pin_cfg = dict(soil.pin_config or {})
        if pin_cfg.get("pin") in (None, "", "GPIO 34"):
            soil.pin_config = {"pin": "A0", "adc_channel": "A0 (10-bit ADC)"}
            flag_modified(soil, "pin_config")
        cfg = dict(soil.configuration or {})
        desc = cfg.get("description", "")
        if not desc or "Capacitive" in desc or "volumetric root-zone" in desc:
            cfg["description"] = RESISTIVE_SOIL_DESCRIPTION
        cal = dict(cfg.get("calibration") or {})
        # Remove legacy capacitive defaults (3200 / 1350) if still present
        if cal.get("raw_dry") == 3200 and cal.get("raw_wet") == 1350:
            cal["raw_dry"] = None
            cal["raw_wet"] = None
        if "raw_dry" not in cal:
            cal["raw_dry"] = None
        if "raw_wet" not in cal:
            cal["raw_wet"] = None
        cfg["calibration"] = cal
        soil.configuration = cfg
        flag_modified(soil, "configuration")

    for sid, expected_pin_cfg in (
        ("temperature_01", {"pin": "D2"}),
        ("humidity_01", {"pin": "D2"}),
        ("rain_01", {"pin": "D5", "active_low": True}),
    ):
        s = session.get(Sensor, sid)
        if s:
            pin_cfg = dict(s.pin_config or {})
            if pin_cfg.get("pin") in ("GPIO 4", "GPIO 27"):
                s.pin_config = expected_pin_cfg
                flag_modified(s, "pin_config")

    session.flush()


def seed_initial_data(session: Session, with_history: bool = True) -> None:
    """Populate default devices and actual NodeMCU ESP8266 hardware profiles."""
    if session.query(Device).count() == 0:
        devices = [
            Device(
                device_id="ESP32_01",
                name="Main Field Monitoring Unit",
                location="Plot A — Primary Crop Bed",
                device_type="NodeMCU V3 (ESP8266)",
                status="simulated",
                operating_mode="SIMULATION",
                firmware_version="v1.0.0-esp8266",
                auth_token="esp32-01-dev-token",
                metadata_json={
                    "indicators": {
                        "buzzer": "Not yet integrated",
                        "rgb_red": "Not yet integrated",
                        "rgb_green": "Not yet integrated",
                        "rgb_blue": "Not yet integrated",
                    },
                    "notes": (
                        "Primary NodeMCU V3 (ESP8266) field controller retaining device_id ESP32_01 "
                        "for API/database compatibility. Pins: Soil AO->A0, DHT11->D2, FC-37 DO->D5."
                    ),
                },
            ),
            Device(
                device_id="ESP32_02",
                name="Greenhouse Monitoring Unit",
                location="Polyhouse Zone 1",
                device_type="ESP8266 / ESP32 Node",
                status="offline",
                operating_mode="OFFLINE",
                firmware_version="pending",
                auth_token="esp32-02-dev-token",
                metadata_json={"notes": "Prepared for future greenhouse BH1750, BME280, and CO2 sensors."},
            ),
            Device(
                device_id="ESP32_03",
                name="Water Management Unit",
                location="Irrigation Pump & Tank",
                device_type="ESP8266 / ESP32 Node",
                status="offline",
                operating_mode="OFFLINE",
                firmware_version="pending",
                auth_token="esp32-03-dev-token",
                metadata_json={"notes": "Prepared for future ultrasonic tank level and flow monitoring modules."},
            ),
        ]
        session.add_all(devices)
        session.flush()

    if session.query(Sensor).count() == 0:
        initial_sensors = [
            {
                "sensor_id": "soil_moisture_01",
                "catalog_key": "resistive_soil_moisture",
                "name": "Resistive Soil Moisture Sensor",
                "pin_config": {"pin": "A0", "adc_channel": "A0 (10-bit ADC)"},
                "order": 1,
            },
            {
                "sensor_id": "temperature_01",
                "catalog_key": "dht11_temperature",
                "name": "DHT11 Air Temperature Sensor",
                "pin_config": {"pin": "D2"},
                "order": 2,
            },
            {
                "sensor_id": "humidity_01",
                "catalog_key": "dht11_humidity",
                "name": "DHT11 Relative Humidity Sensor",
                "pin_config": {"pin": "D2"},
                "order": 3,
            },
            {
                "sensor_id": "rain_01",
                "catalog_key": "fc37_rain",
                "name": "FC-37 Rain / Wetness Sensor",
                "pin_config": {"pin": "D5", "active_low": True},
                "order": 4,
            },
        ]

        for item in initial_sensors:
            cat = get_catalog_item(item["catalog_key"])
            sensor = Sensor(
                sensor_id=item["sensor_id"],
                catalog_key=item["catalog_key"],
                name=item["name"],
                category=cat["category"],
                role=cat["role"],
                measurement_type=cat["measurement_type"],
                unit=cat["unit"],
                device_id="ESP32_01",
                interface=cat["default_interface"],
                pin_config=item["pin_config"],
                configuration={
                    "description": cat["purpose"],
                    "display": {
                        "widget_type": cat["widget_type"],
                        "order": item["order"],
                        "show_on_dashboard": True,
                    },
                    "thresholds": dict(cat["default_thresholds"]),
                    "calibration": dict(cat["calibration_defaults"]),
                    "simulation": {
                        "enabled": True,
                        **cat["simulation_profile"],
                    },
                },
                enabled=True,
                status="SIMULATED",
                data_source="simulated",
            )
            session.add(sensor)
        session.flush()
    else:
        sync_hardware_metadata(session)

    if with_history and session.query(SensorReading).count() == 0:
        simulator.generate_historical_data(session, hours=12, step_minutes=30)
        simulator.step_all(session)
        session.flush()
