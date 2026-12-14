"""Alerts and physical indicator status REST API routes."""

from flask import Blueprint, jsonify, request

from database import session_scope
from services.alert_engine import AlertEngine

alert_bp = Blueprint("alert_bp", __name__)


@alert_bp.get("/api/alerts")
def get_alerts():
    severity = request.args.get("severity")
    ack_param = request.args.get("acknowledged")
    limit = request.args.get("limit", default=100, type=int)

    acknowledged = None
    if ack_param is not None:
        if ack_param.lower() == "true":
            acknowledged = True
        elif ack_param.lower() == "false":
            acknowledged = False

    with session_scope() as session:
        alerts = AlertEngine.list_alerts(
            session, severity=severity, acknowledged=acknowledged, limit=limit
        )
        indicators = AlertEngine.get_hardware_indicator_state(session)
        return jsonify(
            {
                "alerts": alerts,
                "count": len(alerts),
                "hardware_indicators": indicators,
            }
        ), 200


@alert_bp.post("/api/alerts/<int:alert_id>/acknowledge")
def acknowledge_alert(alert_id: int):
    try:
        with session_scope() as session:
            alert = AlertEngine.acknowledge_alert(session, alert_id)
            return jsonify({"message": "Alert acknowledged.", "alert": alert}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404


@alert_bp.post("/api/alerts/acknowledge-all")
def acknowledge_all_alerts():
    with session_scope() as session:
        count = AlertEngine.acknowledge_all(session)
        return jsonify({"message": f"Acknowledged {count} alerts.", "count": count}), 200


@alert_bp.get("/api/hardware-indicators")
def get_hardware_indicators():
    with session_scope() as session:
        return jsonify(AlertEngine.get_hardware_indicator_state(session)), 200


@alert_bp.get("/api/hardware-status")
def get_hardware_status():
    with session_scope() as session:
        return jsonify(AlertEngine.get_hardware_status_panel(session)), 200


@alert_bp.post("/api/hardware-indicators/mute-buzzer")
def mute_buzzer():
    data = request.get_json(silent=True) or {}
    minutes = int(data.get("minutes", 15))
    with session_scope() as session:
        state = AlertEngine.mute_buzzer(session, minutes=max(1, min(minutes, 240)))
        return jsonify({"message": f"Buzzer muted for {minutes} minutes.", "state": state}), 200


@alert_bp.post("/api/hardware-indicators/unmute-buzzer")
def unmute_buzzer():
    with session_scope() as session:
        state = AlertEngine.unmute_buzzer(session)
        return jsonify({"message": "Buzzer unmuted.", "state": state}), 200


@alert_bp.post("/api/hardware-indicators/sound")
def toggle_alert_sound():
    data = request.get_json(silent=True)
    if data is None or "enabled" not in data:
        return jsonify({"error": "enabled boolean is required."}), 400
    with session_scope() as session:
        state = AlertEngine.set_sound_enabled(session, bool(data["enabled"]))
        label = "enabled" if bool(data["enabled"]) else "disabled"
        return jsonify({"message": f"Alert sound {label}.", "state": state}), 200
