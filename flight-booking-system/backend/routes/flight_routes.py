from flask import Blueprint, current_app, jsonify, request

from middleware.auth_middleware import rate_limit

flight_bp = Blueprint("flights", __name__, url_prefix="/api/v1/flights")


@flight_bp.get("/airports")
def list_airports():
    return jsonify(current_app.flight_service.list_airports()), 200


@flight_bp.post("/search")
@rate_limit(max_requests=60, window_seconds=60)
def search_flights():
    payload = request.get_json(silent=True) or {}
    if not payload.get("legs"):
        return jsonify({"detail": "At least one search leg is required."}), 400
    return jsonify(current_app.flight_service.search_flights(payload)), 200


@flight_bp.get("/<flight_id>/seats")
def get_seats(flight_id: str):
    holder_id = request.args.get("holder_id")
    body, status = current_app.flight_service.get_seat_map(flight_id, holder_id=holder_id)
    return jsonify(body), status


@flight_bp.post("/holds")
def hold_seats():
    data = request.get_json(silent=True) or {}
    body, status = current_app.booking_service.hold_seats(
        flight_id=data.get("flight_id", ""),
        seat_ids=data.get("seat_ids", []),
        holder_id=data.get("holder_id", ""),
    )
    return jsonify(body), status


@flight_bp.delete("/holds/<flight_id>/<seat_id>")
def release_hold(flight_id: str, seat_id: str):
    holder_id = request.args.get("holder_id", "")
    return jsonify(current_app.booking_service.release_hold(flight_id, seat_id, holder_id)), 200

