"""Tests for SensorRegistry, SensorManager, Future Expansion catalogue, and calibration."""


def test_seeded_initial_sensors_and_catalog(client):
    res = client.get("/api/sensors")
    assert res.status_code == 200
    sensors = res.get_json()["sensors"]
    ids = {s["sensor_id"] for s in sensors}
    assert {"soil_moisture_01", "temperature_01", "humidity_01", "rain_01"}.issubset(ids)
    for s in sensors:
        assert s["status"] == "SIMULATED"
        assert s["data_source"] == "simulated"

    cat_res = client.get("/api/catalog")
    assert cat_res.status_code == 200
    cat = cat_res.get_json()
    assert cat["count"] >= 35
    statuses = {c["catalog_key"]: c["integration_status"] for c in cat["sensors"]}
    assert statuses["resistive_soil_moisture"] == "SIMULATED"
    assert "capacitive_soil_moisture" not in statuses
    assert statuses["soil_ph"] == "PLANNED"
    assert statuses["bh1750_light"] == "PLANNED"

    soil_res = client.get("/api/sensors/soil_moisture_01")
    assert soil_res.status_code == 200
    soil = soil_res.get_json()["sensor"]
    assert soil["name"] == "Resistive Soil Moisture Sensor"
    assert soil["device_id"] == "ESP32_01"
    assert soil["interface"] == "ADC"
    assert soil["pin_config"]["pin"] == "A0"
    assert soil["unit"] == "%"
    assert soil["is_calibrated"] is False
    assert soil["calibration"]["raw_dry"] is None
    assert soil["calibration"]["raw_wet"] is None
    assert "capacitive" not in soil["description"].lower()


def test_register_future_sensor_not_falsely_connected(client):
    res = client.post(
        "/api/sensors/register",
        json={
            "catalog_key": "bh1750_light",
            "sensor_id": "bh1750_01",
            "name": "BH1750 Light Sensor",
            "category": "weather",
            "measurement_type": "light_intensity",
            "unit": "lux",
            "device_id": "ESP32_01",
            "interface": "I2C",
            "pin_config": {"pin": "GPIO 21/22 (0x23)"},
            # Even if caller passes CONNECTED, backend refuses to mark connected before real data arrives
            "status": "CONNECTED",
        },
    )
    assert res.status_code == 201
    sensor = res.get_json()["sensor"]
    assert sensor["sensor_id"] == "bh1750_01"
    assert sensor["status"] == "NOT CONFIGURED"
    assert sensor["data_source"] == "none"


def test_sensor_enable_disable_config_and_reorder(client):
    r_dis = client.post("/api/sensors/rain_01/disable")
    assert r_dis.status_code == 200
    assert r_dis.get_json()["sensor"]["enabled"] is False

    r_en = client.post("/api/sensors/rain_01/enable")
    assert r_en.status_code == 200
    assert r_en.get_json()["sensor"]["enabled"] is True

    r_cfg = client.put(
        "/api/sensors/soil_moisture_01/config",
        json={"thresholds": {"crit_low": 20.0, "warn_low": 30.0}},
    )
    assert r_cfg.status_code == 200
    assert r_cfg.get_json()["sensor"]["thresholds"]["crit_low"] == 20.0

    r_ord = client.post(
        "/api/sensors/reorder",
        json={"sensor_ids": ["rain_01", "humidity_01", "temperature_01", "soil_moisture_01"]},
    )
    assert r_ord.status_code == 200
    ordered_ids = [s["sensor_id"] for s in r_ord.get_json()["sensors"]]
    assert ordered_ids[:4] == ["rain_01", "humidity_01", "temperature_01", "soil_moisture_01"]


def test_soil_calibration_validation_and_inverted_adc(client):
    # Equal dry/wet must be rejected (avoid division by zero)
    bad_eq = client.put(
        "/api/sensors/soil_moisture_01/config",
        json={"calibration": {"raw_dry": 500, "raw_wet": 500}},
    )
    assert bad_eq.status_code == 400

    # One-sided calibration rejected
    bad_half = client.put(
        "/api/sensors/soil_moisture_01/config",
        json={"calibration": {"raw_dry": 1024, "raw_wet": None}},
    )
    assert bad_half.status_code == 400

    # Inverted ADC curve (raw_dry < raw_wet) with clamping
    ok_inv = client.put(
        "/api/sensors/soil_moisture_01/config",
        json={"calibration": {"raw_dry": 200, "raw_wet": 900}},
    )
    assert ok_inv.status_code == 200
    assert ok_inv.get_json()["sensor"]["is_calibrated"] is True

    ing = client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_01",
            "readings": [
                {"sensor_id": "soil_moisture_01", "measurement": "soil_moisture", "raw_value": 1024, "unit": "%"}
            ],
        },
        headers={"X-Device-Token": "esp32-01-dev-token"},
    )
    assert ing.status_code == 201
    # 1024 > raw_wet (900) clamps cleanly to 100.0%
    assert ing.get_json()["accepted"][0]["value"] == 100.0


def test_non_destructive_metadata_sync_preserves_readings(app):
    import database
    from models import Device, Sensor, SensorReading
    from services.seed import sync_hardware_metadata

    with database.session_scope() as session:
        dev = session.get(Device, "ESP32_01")
        dev.device_type = "ESP32 DevKit v1"
        dev.operating_mode = "HARDWARE"

        soil = session.get(Sensor, "soil_moisture_01")
        soil.catalog_key = "capacitive_soil_moisture"
        soil.name = "Soil Moisture Sensor (Capacitive v1.2)"
        soil.pin_config = {"pin": "GPIO 34", "adc_channel": "ADC1_CH6"}
        soil.current_value = None
        soil.current_raw_value = 1024.0
        soil.data_source = "hardware"
        soil.status = "CONNECTED"
        session.add(
            SensorReading(
                sensor_id="soil_moisture_01",
                device_id="ESP32_01",
                value=None,
                raw_value=1024.0,
                unit="%",
                data_source="hardware",
            )
        )
        session.flush()

        sync_hardware_metadata(session)

        assert session.get(Device, "ESP32_01").device_type == "NodeMCU V3 (ESP8266)"
        assert session.get(Device, "ESP32_01").operating_mode == "HARDWARE"
        migrated = session.get(Sensor, "soil_moisture_01")
        assert migrated.name == "Resistive Soil Moisture Sensor"
        assert migrated.catalog_key == "resistive_soil_moisture"
        assert migrated.pin_config["pin"] == "A0"
        assert migrated.current_raw_value == 1024.0
        assert migrated.current_value is None
        assert session.query(SensorReading).filter_by(sensor_id="soil_moisture_01", raw_value=1024.0).count() == 1
