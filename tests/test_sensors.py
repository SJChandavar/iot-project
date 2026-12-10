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
    assert statuses["capacitive_soil_moisture"] == "SIMULATED"
    assert statuses["soil_ph"] == "PLANNED"
    assert statuses["bh1750_light"] == "PLANNED"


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
