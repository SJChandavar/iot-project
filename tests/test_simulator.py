"""Tests for the SensorSimulator singleton engine."""

import threading


def test_simulator_start_stop_singleton_no_duplicate_threads(client):
    res1 = client.post("/api/simulator/start", json={"interval_seconds": 10})
    assert res1.status_code == 200
    assert res1.get_json()["simulator"]["running"] is True

    # Starting again must not spawn duplicate simulator threads
    res2 = client.post("/api/simulator/start", json={"interval_seconds": 10})
    assert res2.status_code == 200
    sim_threads = [t for t in threading.enumerate() if t.name == "SmartAgriSimulator"]
    assert len(sim_threads) == 1

    res_int = client.post("/api/simulator/interval", json={"interval_seconds": 7})
    assert res_int.status_code == 200
    assert res_int.get_json()["simulator"]["interval_seconds"] == 7

    res_stop = client.post("/api/simulator/stop")
    assert res_stop.status_code == 200
    assert res_stop.get_json()["simulator"]["running"] is False


def test_simulator_step_override_and_history_generation(client):
    step_all = client.post("/api/simulator/step", json={})
    assert step_all.status_code == 200
    assert step_all.get_json()["result"]["devices_updated"] == 1

    step_one = client.post("/api/simulator/step", json={"sensor_id": "temperature_01"})
    assert step_one.status_code == 200
    assert step_one.get_json()["result"]["accepted_count"] == 1

    # Override value and ensure alert triggers when critically low
    ovr = client.post(
        "/api/simulator/override",
        json={"sensor_id": "soil_moisture_01", "value": 18.5},
    )
    assert ovr.status_code == 200
    accepted = ovr.get_json()["result"]["accepted"][0]
    assert accepted["value"] == 18.5
    assert accepted["data_source"] == "simulated"
    assert len(ovr.get_json()["result"]["alerts_triggered"]) >= 1

    hist = client.post("/api/simulator/history", json={"hours": 4, "step_minutes": 60})
    assert hist.status_code == 200
    assert hist.get_json()["inserted"] >= 12


def test_simulator_never_overwrites_hardware_mode_device(client):
    mode_res = client.put("/api/devices/ESP32_01/mode", json={"operating_mode": "HARDWARE"})
    assert mode_res.status_code == 200

    step_one = client.post("/api/simulator/step", json={"sensor_id": "soil_moisture_01"})
    assert step_one.status_code == 400
    assert "HARDWARE mode" in step_one.get_json()["error"]
