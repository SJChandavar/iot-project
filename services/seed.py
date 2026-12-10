"""Initial database seeding for devices, purchased sensor profiles, and demo history."""

from sqlalchemy.orm import Session

from models import Device, Sensor, SensorReading
from services.sensor_catalog import get_catalog_item
from services.simulator import simulator


def seed_initial_data(session: Session, with_history: bool = True) -> None:
    """Populate default ESP32 devices and currently purchased hardware profiles."""
    if session.query(Device).count() == 0:
        devices = [
            Device(
                device_id="ESP32_01",
                name="Main Field Monitoring Unit",
                location="Plot A — Primary Crop Bed",
                device_type="ESP32 DevKit v1",
                status="simulated",
                operating_mode="SIMULATION",
                firmware_version="v1.0.0-sim",
                auth_token="esp32-01-dev-token",
                metadata_json={
                    "indicators": {
                        "buzzer": "GPIO 25",
                        "rgb_red": "GPIO 18",
                        "rgb_green": "GPIO 19",
                        "rgb_blue": "GPIO 21",
                    },
                    "notes": "Primary unit mapped to currently purchased hardware kit (running in simulation mode).",
                },
            ),
            Device(
                device_id="ESP32_02",
                name="Greenhouse Monitoring Unit",
                location="Polyhouse Zone 1",
                device_type="ESP32 DevKit v1",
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
                device_type="ESP32 DevKit v1",
                status="offline",
                operating_mode="OFFLINE",
                firmware_version="pending",
                auth_token="esp32-03-dev-token",
                metadata_json={"notes": "Prepared for future ultrasonic tank level, flow meter, and relay modules."},
            ),
        ]
        session.add_all(devices)
        session.flush()

    if session.query(Sensor).count() == 0:
        initial_sensors = [
            {
                "sensor_id": "soil_moisture_01",
                "catalog_key": "capacitive_soil_moisture",
                "name": "Soil Moisture Sensor (Capacitive v1.2)",
                "pin_config": {"pin": "GPIO 34", "adc_channel": "ADC1_CH6"},
                "order": 1,
            },
            {
                "sensor_id": "temperature_01",
                "catalog_key": "dht11_temperature",
                "name": "DHT11 Air Temperature Sensor",
                "pin_config": {"pin": "GPIO 4"},
                "order": 2,
            },
            {
                "sensor_id": "humidity_01",
                "catalog_key": "dht11_humidity",
                "name": "DHT11 Relative Humidity Sensor",
                "pin_config": {"pin": "GPIO 4"},
                "order": 3,
            },
            {
                "sensor_id": "rain_01",
                "catalog_key": "fc37_rain",
                "name": "FC-37 Rain / Wetness Sensor",
                "pin_config": {"pin": "GPIO 27", "active_low": True},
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

    if with_history and session.query(SensorReading).count() == 0:
        simulator.generate_historical_data(session, hours=12, step_minutes=30)
        simulator.step_all(session)
        session.flush()
