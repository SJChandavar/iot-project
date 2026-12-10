"""End-to-end API and page navigation tests for Smart Agriculture Advisor."""

from datetime import datetime, timezone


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
                "raw_value": 2275,  # halfway between 3200 dry and 1350 wet -> 50%
                "unit": "%",
            },
            {
                "sensor_id": "temperature_01",
                "measurement": "temperature",
                "value": 29.5,
                "unit": "C",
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

    # Valid token ingests all 3 readings & transitions sensors to CONNECTED
    ok = client.post(
        "/api/sensor-data",
        json=payload,
        headers={"X-Device-Token": "esp32-01-dev-token"},
    )
    assert ok.status_code == 201
    body = ok.get_json()
    assert body["accepted_count"] == 3
    soil_item = [x for x in body["accepted"] if x["sensor_id"] == "soil_moisture_01"][0]
    assert soil_item["value"] == 50.0
    assert soil_item["raw_value"] == 2275.0
    assert soil_item["data_source"] == "hardware"

    # Duplicate exact timestamp rejected
    dup = client.post(
        "/api/sensor-data",
        json=payload,
        headers={"X-Device-Token": "esp32-01-dev-token"},
    )
    assert dup.status_code == 422
    assert dup.get_json()["rejected_count"] == 3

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
