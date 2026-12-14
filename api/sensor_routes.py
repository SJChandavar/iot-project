"""Sensor registry and universal telemetry API routes."""

from flask import Blueprint, Response, current_app, jsonify, request

from database import session_scope
from services.alert_engine import AlertEngine
from services.sensor_data_service import SensorDataService
from services.sensor_manager import SensorManager

sensor_bp = Blueprint("sensor_bp", __name__)


def _extract_device_token() -> str | None:
    token = request.headers.get("X-Device-Token")
    if token:
        return token.strip()
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


@sensor_bp.get("/api/sensors")
def list_sensors():
    category = request.args.get("category")
    enabled_only = request.args.get("enabled_only", "false").lower() == "true"
    device_id = request.args.get("device_id")

    with session_scope() as session:
        AlertEngine.check_stale_sensors(
            session, stale_seconds=current_app.config.get("SENSOR_STALE_SECONDS", 120)
        )
        sensors = SensorManager.list_sensors(
            session,
            category=category,
            enabled_only=enabled_only,
            device_id=device_id,
        )
        return jsonify({"sensors": sensors, "count": len(sensors)}), 200


@sensor_bp.post("/api/sensors/register")
def register_sensor():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON body."}), 400
    try:
        with session_scope() as session:
            sensor = SensorManager.register_sensor(session, data)
            return jsonify({"message": "Sensor registered.", "sensor": sensor}), 201
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@sensor_bp.post("/api/sensors/reorder")
def reorder_sensors():
    data = request.get_json(silent=True) or {}
    ordered_ids = data.get("sensor_ids")
    if not isinstance(ordered_ids, list):
        return jsonify({"error": "sensor_ids must be an array."}), 400
    with session_scope() as session:
        sensors = SensorManager.reorder_widgets(session, ordered_ids)
        return jsonify({"sensors": sensors}), 200


@sensor_bp.get("/api/sensors/<sensor_id>")
def get_sensor(sensor_id: str):
    with session_scope() as session:
        AlertEngine.check_stale_sensors(
            session, stale_seconds=current_app.config.get("SENSOR_STALE_SECONDS", 30)
        )
        sensor = SensorManager.get_sensor(session, sensor_id)
        if not sensor:
            return jsonify({"error": f"Sensor '{sensor_id}' not found."}), 404
        return jsonify({"sensor": sensor}), 200


@sensor_bp.put("/api/sensors/<sensor_id>/config")
def update_sensor_config(sensor_id: str):
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON body."}), 400
    try:
        with session_scope() as session:
            sensor = SensorManager.update_sensor_config(session, sensor_id, data)
            return jsonify({"message": "Sensor configuration updated.", "sensor": sensor}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@sensor_bp.post("/api/sensors/<sensor_id>/enable")
def enable_sensor(sensor_id: str):
    try:
        with session_scope() as session:
            sensor = SensorManager.set_enabled(session, sensor_id, True)
            return jsonify({"message": "Sensor enabled.", "sensor": sensor}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404


@sensor_bp.post("/api/sensors/<sensor_id>/disable")
def disable_sensor(sensor_id: str):
    try:
        with session_scope() as session:
            sensor = SensorManager.set_enabled(session, sensor_id, False)
            return jsonify({"message": "Sensor disabled.", "sensor": sensor}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404


@sensor_bp.get("/api/sensors/<sensor_id>/history")
def get_sensor_history(sensor_id: str):
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    limit = request.args.get("limit", default=200, type=int)

    try:
        with session_scope() as session:
            sensor = SensorManager.get_sensor(session, sensor_id)
            if not sensor:
                return jsonify({"error": f"Sensor '{sensor_id}' not found."}), 404
            history = SensorDataService.get_history(
                session,
                sensor_id=sensor_id,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
            )
            return jsonify({"sensor": sensor, "readings": history, "count": len(history)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@sensor_bp.post("/api/sensor-data")
def ingest_sensor_data():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400

    require_auth = current_app.config.get("REQUIRE_DEVICE_AUTH", True)
    token = _extract_device_token()

    try:
        with session_scope() as session:
            result = SensorDataService.ingest_batch(
                session,
                data,
                provided_token=token,
                require_auth=require_auth,
                default_data_source="hardware",
            )
            if result["accepted_count"] == 0 and (
                result["unknown_count"] > 0 or result["rejected_count"] > 0
            ):
                status_code = 422
            elif result["unknown_count"] > 0 or result["rejected_count"] > 0:
                status_code = 207
            else:
                status_code = 201
            return jsonify(result), status_code
    except PermissionError as exc:
        return jsonify({"error": str(exc)}), 401
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@sensor_bp.get("/api/sensor-data/latest")
def get_latest_sensor_data():
    with session_scope() as session:
        AlertEngine.check_stale_sensors(
            session, stale_seconds=current_app.config.get("SENSOR_STALE_SECONDS", 120)
        )
        latest = SensorDataService.get_latest_readings(session)
        return jsonify({"readings": latest, "count": len(latest)}), 200


@sensor_bp.get("/api/sensor-data/history")
def get_all_sensor_history():
    sensor_id = request.args.get("sensor_id")
    device_id = request.args.get("device_id")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    data_source = request.args.get("data_source")
    limit = request.args.get("limit", default=500, type=int)

    try:
        with session_scope() as session:
            rows = SensorDataService.get_history(
                session,
                sensor_id=sensor_id,
                device_id=device_id,
                start_date=start_date,
                end_date=end_date,
                data_source=data_source,
                limit=limit,
            )
            return jsonify({"readings": rows, "count": len(rows)}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@sensor_bp.get("/api/sensor-data/export")
def export_sensor_history_csv():
    sensor_id = request.args.get("sensor_id")
    device_id = request.args.get("device_id")
    start_date = request.args.get("start_date")
    end_date = request.args.get("end_date")
    limit = request.args.get("limit", default=2000, type=int)

    try:
        with session_scope() as session:
            csv_text = SensorDataService.export_csv(
                session,
                sensor_id=sensor_id,
                device_id=device_id,
                start_date=start_date,
                end_date=end_date,
                limit=limit,
            )
            return Response(
                csv_text,
                mimetype="text/csv",
                headers={
                    "Content-Disposition": "attachment; filename=smart_agriculture_sensor_history.csv"
                },
            )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
