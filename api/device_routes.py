"""Device management REST API routes."""

from flask import Blueprint, jsonify, request

from database import session_scope
from services.device_manager import DeviceManager

device_bp = Blueprint("device_bp", __name__)


@device_bp.get("/api/devices")
def list_devices():
    include_tokens = request.args.get("include_tokens", "false").lower() == "true"
    with session_scope() as session:
        devices = DeviceManager.list_devices(session, include_tokens=include_tokens)
        return jsonify({"devices": devices, "count": len(devices)}), 200


@device_bp.post("/api/devices/register")
def register_device():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON body."}), 400
    try:
        with session_scope() as session:
            device = DeviceManager.register_device(session, data)
            return jsonify({"message": "Device registered.", "device": device}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@device_bp.get("/api/devices/<device_id>")
def get_device(device_id: str):
    include_token = request.args.get("include_token", "false").lower() == "true"
    with session_scope() as session:
        device = DeviceManager.get_device(session, device_id, include_token=include_token)
        if not device:
            return jsonify({"error": f"Device '{device_id}' not found."}), 404
        return jsonify({"device": device}), 200


@device_bp.put("/api/devices/<device_id>/mode")
def update_device_mode(device_id: str):
    data = request.get_json(silent=True) or {}
    mode = data.get("operating_mode")
    try:
        with session_scope() as session:
            device = DeviceManager.update_device_mode(session, device_id, mode)
            return jsonify({"message": "Device operating mode updated.", "device": device}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@device_bp.post("/api/devices/<device_id>/rotate-token")
def rotate_device_token(device_id: str):
    try:
        with session_scope() as session:
            device = DeviceManager.rotate_token(session, device_id)
            return jsonify({"message": "Device token rotated.", "device": device}), 200
    except LookupError as exc:
        return jsonify({"error": str(exc)}), 404
