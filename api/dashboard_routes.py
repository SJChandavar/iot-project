"""Dashboard summary, simulator controls, catalog, and domain advisory API routes."""

from flask import Blueprint, current_app, jsonify, request

from database import session_scope
from models import Device, Sensor, SensorReading
from services.advisory_service import AdvisoryService
from services.alert_engine import AlertEngine
from services.sensor_catalog import CATEGORIES, get_catalog_item
from services.sensor_manager import SensorManager
from services.sensor_registry import SensorRegistry
from services.simulator import simulator

dashboard_bp = Blueprint("dashboard_bp", __name__)


@dashboard_bp.get("/api/dashboard/summary")
def dashboard_summary():
    with session_scope() as session:
        AlertEngine.check_stale_sensors(
            session, stale_seconds=current_app.config.get("SENSOR_STALE_SECONDS", 120)
        )
        sensors = SensorManager.list_sensors(session)
        devices = session.query(Device).all()
        total_readings = session.query(SensorReading).count()
        active_alerts = AlertEngine.list_alerts(session, acknowledged=False, limit=10)
        indicators = AlertEngine.get_hardware_indicator_state(session)
        hardware_status = AlertEngine.get_hardware_status_panel(session)
        irrigation = AdvisoryService.get_irrigation_advisory(session)
        sim_status = simulator.status(session)

        status_counts = {
            "CONNECTED": 0,
            "SIMULATED": 0,
            "DISCONNECTED": 0,
            "NOT CONFIGURED": 0,
            "PLANNED": 0,
        }
        for s in sensors:
            st = s["status"]
            status_counts[st] = status_counts.get(st, 0) + 1

        return jsonify(
            {
                "sensors": sensors,
                "sensor_counts": {
                    "total_registered": len(sensors),
                    "enabled": sum(1 for s in sensors if s["enabled"]),
                    "by_status": status_counts,
                },
                "device_counts": {
                    "total": len(devices),
                    "online": sum(1 for d in devices if d.status == "online"),
                    "simulated": sum(1 for d in devices if d.status == "simulated"),
                    "offline": sum(1 for d in devices if d.status == "offline"),
                },
                "total_readings": total_readings,
                "active_alerts": active_alerts,
                "active_alert_count": len(active_alerts),
                "hardware_indicators": indicators,
                "hardware_status": hardware_status,
                "irrigation_advisory": irrigation,
                "simulator": sim_status,
            }
        ), 200


# ---------------------------------------------------------------------------
# Future Expansion Catalogue
# ---------------------------------------------------------------------------
@dashboard_bp.get("/api/catalog")
def get_catalog():
    category = request.args.get("category")
    with session_scope() as session:
        registered = session.query(Sensor).all()
        items = SensorRegistry.get_catalog_with_status(registered)
        if category and category != "all":
            items = [i for i in items if i["category"] == category]
        return jsonify(
            {
                "categories": CATEGORIES,
                "sensors": items,
                "count": len(items),
            }
        ), 200


@dashboard_bp.get("/api/catalog/<catalog_key>")
def get_catalog_detail(catalog_key: str):
    item = get_catalog_item(catalog_key)
    if not item:
        return jsonify({"error": f"Catalog sensor '{catalog_key}' not found."}), 404
    with session_scope() as session:
        registered = session.query(Sensor).all()
        enriched = [
            e for e in SensorRegistry.get_catalog_with_status(registered)
            if e["catalog_key"] == catalog_key
        ]
        return jsonify({"sensor": enriched[0] if enriched else item}), 200


# ---------------------------------------------------------------------------
# Simulator Control
# ---------------------------------------------------------------------------
@dashboard_bp.get("/api/simulator/status")
def get_simulator_status():
    with session_scope() as session:
        return jsonify(simulator.status(session)), 200


@dashboard_bp.post("/api/simulator/start")
def start_simulator():
    data = request.get_json(silent=True) or {}
    interval = data.get("interval_seconds")
    state = simulator.start(interval_seconds=interval)
    return jsonify({"message": "Simulation started.", "simulator": state}), 200


@dashboard_bp.post("/api/simulator/stop")
def stop_simulator():
    state = simulator.stop()
    return jsonify({"message": "Simulation stopped.", "simulator": state}), 200


@dashboard_bp.post("/api/simulator/interval")
def set_simulator_interval():
    data = request.get_json(silent=True) or {}
    if "interval_seconds" not in data:
        return jsonify({"error": "interval_seconds is required."}), 400
    try:
        interval = int(data["interval_seconds"])
    except (TypeError, ValueError):
        return jsonify({"error": "interval_seconds must be an integer."}), 400
    state = simulator.set_interval(interval)
    return jsonify({"message": "Simulation interval updated.", "simulator": state}), 200


@dashboard_bp.post("/api/simulator/step")
def step_simulator():
    data = request.get_json(silent=True) or {}
    sensor_id = data.get("sensor_id")
    try:
        with session_scope() as session:
            if sensor_id:
                res = simulator.step_sensor(session, sensor_id)
            else:
                res = simulator.step_all(session)
            return jsonify({"message": "Simulation step executed.", "result": res}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@dashboard_bp.post("/api/simulator/override")
def override_simulated_value():
    data = request.get_json(silent=True) or {}
    sensor_id = data.get("sensor_id")
    if not sensor_id or "value" not in data:
        return jsonify({"error": "sensor_id and value are required."}), 400
    try:
        with session_scope() as session:
            res = simulator.set_manual_value(session, sensor_id, data["value"])
            return jsonify({"message": "Simulated value updated.", "result": res}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@dashboard_bp.post("/api/simulator/sensor/<sensor_id>/toggle")
def toggle_sensor_simulation(sensor_id: str):
    data = request.get_json(silent=True) or {}
    if "enabled" not in data:
        return jsonify({"error": "enabled boolean is required."}), 400
    try:
        with session_scope() as session:
            sensor = simulator.set_sensor_simulation_enabled(
                session, sensor_id, bool(data["enabled"])
            )
            return jsonify({"message": "Sensor simulation updated.", "sensor": sensor}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404


@dashboard_bp.post("/api/simulator/history")
def generate_simulator_history():
    data = request.get_json(silent=True) or {}
    hours = int(data.get("hours", 24))
    step_minutes = int(data.get("step_minutes", 30))
    with session_scope() as session:
        res = simulator.generate_historical_data(
            session, hours=hours, step_minutes=step_minutes
        )
        return jsonify({"message": "Historical simulated data generated.", **res}), 200


# ---------------------------------------------------------------------------
# Domain Advisories (Irrigation, Soil Analysis, Weather)
# ---------------------------------------------------------------------------
@dashboard_bp.get("/api/advisory/irrigation")
def get_irrigation_advisory():
    with session_scope() as session:
        return jsonify(AdvisoryService.get_irrigation_advisory(session)), 200


@dashboard_bp.put("/api/advisory/irrigation/thresholds")
def update_irrigation_thresholds():
    data = request.get_json(silent=True) or {}
    try:
        with session_scope() as session:
            thresholds = AdvisoryService.update_irrigation_thresholds(session, data)
            advisory = AdvisoryService.get_irrigation_advisory(session)
            return jsonify({"thresholds": thresholds, "advisory": advisory}), 200
    except (TypeError, ValueError) as exc:
        return jsonify({"error": str(exc)}), 400


@dashboard_bp.get("/api/advisory/soil")
def get_soil_analysis():
    with session_scope() as session:
        return jsonify(AdvisoryService.get_soil_analysis(session)), 200


@dashboard_bp.get("/api/advisory/weather")
def get_weather_monitoring():
    with session_scope() as session:
        return jsonify(AdvisoryService.get_weather_monitoring(session)), 200
