"""End-to-end API and page navigation tests for Smart Agriculture Advisor."""

from datetime import datetime, timedelta, timezone


def test_all_12_navigation_pages_return_200(client):
    routes = [
        "/",
        "/monitoring",
        "/sensors",
        "/devices",
        "/crop-recommendation",
        "/soil-analysis",
        "/weather",
        "/irrigation",
        "/analytics",
        "/alerts",
        "/future-expansion",
        "/about",
        "/health",
    ]
    for route in routes:
        res = client.get(route)
        assert res.status_code == 200, f"Route {route} returned {res.status_code}"


def test_universal_sensor_api_auth_batch_unknown_and_calibration(client):
    ts = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    payload = {
        "device_id": "ESP32_01",
        "timestamp": ts,
        "readings": [
            {
                "sensor_id": "soil_moisture_01",
                "measurement": "soil_moisture",
                "raw_value": 1024,
                "unit": "%",
            },
            {
                "sensor_id": "temperature_01",
                "measurement": "temperature",
                "value": 29.5,
                "unit": "C",
            },
            {
                "sensor_id": "humidity_01",
                "measurement": "humidity",
                "value": 64.0,
                "unit": "%",
            },
            {
                "sensor_id": "rain_01",
                "measurement": "rain_detected",
                "value": False,
                "unit": "boolean",
            },
        ],
    }

    # Missing token must fail authentication
    unauth = client.post("/api/sensor-data", json=payload)
    assert unauth.status_code == 401

    # Valid token ingests all 4 readings; uncalibrated soil moisture stores raw_value with value=None
    ok = client.post(
        "/api/sensor-data",
        json=payload,
        headers={"X-Device-Token": "esp32-01-dev-token"},
    )
    assert ok.status_code == 201
    body = ok.get_json()
    assert body["accepted_count"] == 4
    soil_item = [x for x in body["accepted"] if x["sensor_id"] == "soil_moisture_01"][0]
    assert soil_item["value"] is None
    assert soil_item["raw_value"] == 1024.0
    assert soil_item["data_source"] == "hardware"

    # Sensor detail reflects uncalibrated state without fabricated %
    s_detail = client.get("/api/sensors/soil_moisture_01").get_json()["sensor"]
    assert s_detail["is_calibrated"] is False
    assert s_detail["current_value"] is None
    assert s_detail["current_raw_value"] == 1024.0

    # Configure dry/wet calibration -> immediately recalculates current_value & converts future raw ADC
    cal_res = client.put(
        "/api/sensors/soil_moisture_01/config",
        json={"calibration": {"raw_dry": 1024, "raw_wet": 380}},
    )
    assert cal_res.status_code == 200
    assert cal_res.get_json()["sensor"]["is_calibrated"] is True
    assert cal_res.get_json()["sensor"]["current_value"] == 0.0

    cal_ing = client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_01",
            "readings": [
                {
                    "sensor_id": "soil_moisture_01",
                    "measurement": "soil_moisture",
                    "raw_value": 702,  # halfway between 1024 dry and 380 wet -> 50%
                    "unit": "%",
                }
            ],
        },
        headers={"X-Device-Token": "esp32-01-dev-token"},
    )
    assert cal_ing.status_code == 201
    assert cal_ing.get_json()["accepted"][0]["value"] == 50.0

    # Duplicate exact timestamp rejected
    dup = client.post(
        "/api/sensor-data",
        json=payload,
        headers={"X-Device-Token": "esp32-01-dev-token"},
    )
    assert dup.status_code == 422
    assert dup.get_json()["rejected_count"] == 4

    # Unknown sensor is never silently stored
    unk = client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_01",
            "readings": [
                {
                    "sensor_id": "mystery_sensor_99",
                    "measurement": "radiation",
                    "value": 12.3,
                    "unit": "mSv",
                }
            ],
        },
        headers={"X-Device-Token": "esp32-01-dev-token"},
    )
    assert unk.status_code == 422
    assert unk.get_json()["unknown_count"] == 1
    assert unk.get_json()["unknown_sensors"][0]["sensor_id"] == "mystery_sensor_99"


def test_device_registration_alerts_advisories_and_csv_export(client):
    # Register new device
    dev_res = client.post(
        "/api/devices/register",
        json={
            "device_id": "ESP32_04",
            "name": "Orchard Node",
            "location": "East Plot",
            "operating_mode": "OFFLINE",
        },
    )
    assert dev_res.status_code == 201
    assert dev_res.get_json()["device"]["device_id"] == "ESP32_04"

    dev_list = client.get("/api/devices")
    assert dev_list.status_code == 200
    assert dev_list.get_json()["count"] == 4

    # Trigger critical low moisture alert twice -> duplicate suppression keeps 1 alert
    token = "esp32-01-dev-token"
    for val in (15.0, 14.0):
        client.post(
            "/api/sensor-data",
            json={
                "device_id": "ESP32_01",
                "readings": [
                    {
                        "sensor_id": "soil_moisture_01",
                        "measurement": "soil_moisture",
                        "value": val,
                        "unit": "%",
                    }
                ],
            },
            headers={"X-Device-Token": token},
        )

    alerts_res = client.get("/api/alerts")
    assert alerts_res.status_code == 200
    alerts_data = alerts_res.get_json()
    low_moist_alerts = [a for a in alerts_data["alerts"] if a["alert_type"] == "Low soil moisture"]
    assert len(low_moist_alerts) == 1
    assert alerts_data["hardware_indicators"]["rgb_led"]["color"] == "Red"

    # Acknowledge alert -> RGB returns to Green
    ack_res = client.post(f"/api/alerts/{low_moist_alerts[0]['id']}/acknowledge")
    assert ack_res.status_code == 200
    ind_res = client.get("/api/hardware-indicators")
    assert ind_res.get_json()["rgb_led"]["color"] == "Green"

    # Dashboard summary, history & CSV export
    sum_res = client.get("/api/dashboard/summary")
    assert sum_res.status_code == 200
    assert sum_res.get_json()["total_readings"] >= 2

    hist_res = client.get("/api/sensor-data/history?sensor_id=soil_moisture_01")
    assert hist_res.status_code == 200
    assert hist_res.get_json()["count"] >= 2

    csv_res = client.get("/api/sensor-data/export?sensor_id=soil_moisture_01")
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["Content-Type"]
    assert "soil_moisture_01" in csv_res.get_data(as_text=True)

    # Soil, weather & irrigation advisories
    assert client.get("/api/advisory/soil").status_code == 200
    assert client.get("/api/advisory/weather").status_code == 200
    irr_res = client.get("/api/advisory/irrigation")
    assert irr_res.status_code == 200
    assert irr_res.get_json()["automation"]["pump_activated"] is False


def test_hardware_status_controls_and_stale_alert_suppression(client):
    # Hardware status endpoint returns controller, 4 sensors, RGB LED, and buzzer
    hw_res = client.get("/api/hardware-status")
    assert hw_res.status_code == 200
    hw = hw_res.get_json()
    assert hw["controller"]["device_id"] == "ESP32_01"
    assert set(hw["sensors"].keys()) == {"soil_moisture", "temperature", "humidity", "rain"}
    assert hw["rgb_led"]["reported_state"] == "NOT_REPORTED"
    assert hw["rgb_led"]["verified"] is False
    assert hw["buzzer"]["verified"] is False

    # Post reading with firmware hardware_status and critical low temperature alert
    token = "esp32-01-dev-token"
    ing = client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_01",
            "readings": [
                {"sensor_id": "temperature_01", "measurement": "temperature", "value": 45.0, "unit": "C"},
            ],
            "hardware_status": {
                "rgb_led": {"hardware_enabled": False, "verified": False, "color": "OFF", "state": "DISABLED_PENDING_VERIFICATION"},
                "buzzer": {"hardware_enabled": False, "verified": False, "output_state": "DISABLED_PENDING_VERIFICATION", "pattern": "OFF"},
            },
        },
        headers={"X-Device-Token": token},
    )
    assert ing.status_code == 201
    cmd = ing.get_json()["indicator_command"]
    assert cmd["rgb_color"] == "RED"
    assert cmd["alert_level"] == "CRITICAL"
    assert cmd["buzzer_pattern"] == "CRITICAL_BEEP"

    # Mute -> buzzer pattern becomes OFF, then Unmute restores CRITICAL_BEEP
    mute = client.post("/api/hardware-indicators/mute-buzzer", json={"minutes": 10})
    assert mute.status_code == 200
    assert mute.get_json()["state"]["indicator_command"]["buzzer_pattern"] == "OFF"

    unmute = client.post("/api/hardware-indicators/unmute-buzzer")
    assert unmute.status_code == 200
    assert unmute.get_json()["state"]["indicator_command"]["buzzer_pattern"] == "CRITICAL_BEEP"

    # Disable alert sound -> buzzer pattern becomes OFF; Re-enable restores it
    snd_off = client.post("/api/hardware-indicators/sound", json={"enabled": False})
    assert snd_off.status_code == 200
    assert snd_off.get_json()["state"]["indicator_command"]["buzzer_pattern"] == "OFF"

    snd_on = client.post("/api/hardware-indicators/sound", json={"enabled": True})
    assert snd_on.status_code == 200
    assert snd_on.get_json()["state"]["indicator_command"]["buzzer_pattern"] == "CRITICAL_BEEP"

    # Stale reading from 1 hour ago must NOT trigger alerts or overwrite newer current_value (45.0)
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=1)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    stale = client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_01",
            "timestamp": old_ts,
            "readings": [
                {"sensor_id": "temperature_01", "measurement": "temperature", "value": 5.0, "unit": "C"},
            ],
        },
        headers={"X-Device-Token": token},
    )
    assert stale.status_code == 201
    assert stale.get_json()["alerts_triggered"] == []
    assert client.get("/api/sensors/temperature_01").get_json()["sensor"]["current_value"] == 45.0


def test_rain_sensor_dry_wet_missing_and_stale_states(client):
    import database
    from models import Sensor

    token = "esp32-01-dev-token"

    # Test A: Dry sensor (rain_detected = false) -> NO RAIN (green), bool false stored
    dry_res = client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_01",
            "readings": [
                {"sensor_id": "rain_01", "measurement": "rain_detected", "value": False, "unit": "boolean"},
            ],
        },
        headers={"X-Device-Token": token},
    )
    assert dry_res.status_code == 201
    assert dry_res.get_json()["indicator_command"]["buzzer_pattern"] == "OFF"
    rain_dry = client.get("/api/sensors/rain_01").get_json()["sensor"]
    assert rain_dry["current_value"] is False
    assert isinstance(rain_dry["current_value"], bool)
    assert rain_dry["rain_status"]["state"] == "NO RAIN"
    assert rain_dry["rain_status"]["color"] == "green"
    assert client.get("/api/hardware-status").get_json()["rain_status"]["state"] == "NO RAIN"

    # Test B: Wet sensor (rain_detected = true) -> RAIN DETECTED (yellow), even with normal temperature
    wet_res = client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_01",
            "readings": [
                {"sensor_id": "rain_01", "measurement": "rain_detected", "value": True, "unit": "boolean"},
                {"sensor_id": "temperature_01", "measurement": "temperature", "value": 25.0, "unit": "C"},
            ],
            "hardware_status": {
                "rgb_led": {
                    "hardware_enabled": True,
                    "verified": True,
                    "common_type": "common_cathode",
                    "color": "YELLOW",
                    "state": "RAIN_DETECTED",
                    "active": True,
                },
                "buzzer": {"hardware_enabled": False, "verified": False, "output_state": "DISABLED", "pattern": "OFF"},
            },
        },
        headers={"X-Device-Token": token},
    )
    assert wet_res.status_code == 201
    assert wet_res.get_json()["indicator_command"]["buzzer_pattern"] == "WARNING_BEEP"
    rain_wet = client.get("/api/sensors/rain_01").get_json()["sensor"]
    assert rain_wet["current_value"] is True
    assert isinstance(rain_wet["current_value"], bool)
    assert rain_wet["rain_status"]["state"] == "RAIN DETECTED"
    assert rain_wet["rain_status"]["color"] == "yellow"
    hw_wet = client.get("/api/hardware-status").get_json()
    assert hw_wet["rain_status"]["state"] == "RAIN DETECTED"
    assert hw_wet["rgb_led"]["color"] == "Yellow"
    assert hw_wet["rgb_led"]["reported_state"] == "RAIN_DETECTED"
    assert hw_wet["rgb_led"]["reported_color"] == "YELLOW"

    # Test C: Missing / unavailable reading -> DATA UNAVAILABLE (grey)
    with database.session_scope() as session:
        r = session.get(Sensor, "rain_01")
        r.current_value = None
        r.current_text_value = None
    missing_rain = client.get("/api/sensors/rain_01").get_json()["sensor"]
    assert missing_rain["current_value"] is None
    assert missing_rain["rain_status"]["state"] == "DATA UNAVAILABLE"
    assert missing_rain["rain_status"]["color"] == "grey"

    # Test D: Stale reading (> 30s) -> SENSOR OFFLINE (grey)
    with database.session_scope() as session:
        r = session.get(Sensor, "rain_01")
        r.current_value = 1.0
        r.current_text_value = "true"
        r.data_source = "hardware"
        r.status = "CONNECTED"
        r.last_updated = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=45)
    stale_rain = client.get("/api/sensors/rain_01").get_json()["sensor"]
    assert stale_rain["is_stale"] is True
    assert stale_rain["status"] == "DISCONNECTED"
    assert stale_rain["rain_status"]["state"] == "SENSOR OFFLINE"
    assert stale_rain["rain_status"]["color"] == "grey"
