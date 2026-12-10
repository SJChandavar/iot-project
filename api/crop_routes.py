"""AI Crop Recommendation REST API routes."""

from flask import Blueprint, jsonify, request

from database import session_scope
from services.crop_recommendation import CropRecommendationService

crop_bp = Blueprint("crop_bp", __name__)


@crop_bp.post("/api/crop-recommendation")
def recommend_crop():
    data = request.get_json(silent=True)
    if data is None:
        return jsonify({"error": "Invalid or missing JSON payload."}), 400
    try:
        with session_scope() as session:
            result = CropRecommendationService.predict(session, data, save_history=True)
            return jsonify(result), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@crop_bp.get("/api/crop-recommendation/prefill")
def prefill_crop_inputs():
    with session_scope() as session:
        return jsonify(CropRecommendationService.get_prefill_from_sensors(session)), 200


@crop_bp.get("/api/crop-recommendation/history")
def crop_history():
    limit = request.args.get("limit", default=20, type=int)
    with session_scope() as session:
        rows = CropRecommendationService.list_history(session, limit=limit)
        return jsonify({"recommendations": rows, "count": len(rows)}), 200
