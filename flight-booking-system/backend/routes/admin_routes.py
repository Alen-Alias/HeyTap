import uuid
from flask import Blueprint, current_app, jsonify, request

from middleware.auth_middleware import require_admin
from storage.seed_data import build_seats

admin_bp = Blueprint("admin", __name__, url_prefix="/api/v1/admin")


@admin_bp.post("/flights")
@require_admin
def create_flight():
    data = request.get_json(silent=True) or {}
    required = ["flight_number", "airline_code", "origin_code", "dest_code", "departure_utc", "arrival_utc", "aircraft_type"]
    if any(not data.get(k) for k in required):
        return jsonify({"detail": "Missing required flight fields."}), 400

    fid = f"flt-{uuid.uuid4().hex[:8]}"
    eco_price = int(data.get("economy_price_cents", 45000))
    biz_price = int(data.get("business_price_cents", 215000))
    rows = int(data.get("rows", 10))

    new_flight = {
        "id": fid,
        "flight_number": data["flight_number"].upper(),
        "airline_code": data["airline_code"].upper(),
        "origin_code": data["origin_code"].upper(),
        "dest_code": data["dest_code"].upper(),
        "departure_utc": data["departure_utc"],
        "arrival_utc": data["arrival_utc"],
        "aircraft_type": data["aircraft_type"],
        "status": "SCHEDULED",
        "fares": [
            {"id": f"{fid}-eco-saver", "cabin_class": "ECONOMY", "fare_name": "Saver", "base_price_cents": eco_price, "currency": "USD", "checked_bag_kg": 20, "cabin_bag_kg": 7, "is_refundable": False, "change_fee_cents": 12000},
            {"id": f"{fid}-biz", "cabin_class": "BUSINESS", "fare_name": "Business Plus", "base_price_cents": biz_price, "currency": "USD", "checked_bag_kg": 40, "cabin_bag_kg": 14, "is_refundable": True, "change_fee_cents": 0},
        ],
        "seats": build_seats(fid, rows=rows),
    }

    flights = current_app.store.read("flights", default=[])
    flights.append(new_flight)
    current_app.store.write("flights", flights)
    return jsonify({"flight_id": fid, "flight_number": new_flight["flight_number"], "seats_created": len(new_flight["seats"])}), 201


@admin_bp.patch("/fares/<fare_id>")
@require_admin
def update_fare(fare_id: str):
    data = request.get_json(silent=True) or {}
    if "base_price_cents" not in data:
        return jsonify({"detail": "base_price_cents is required."}), 400

    flights = current_app.store.read("flights", default=[])
    for f in flights:
        for fare in f["fares"]:
            if fare["id"] == fare_id:
                fare["base_price_cents"] = int(data["base_price_cents"])
                if "is_refundable" in data:
                    fare["is_refundable"] = bool(data["is_refundable"])
                current_app.store.write("flights", flights)
                return jsonify({"fare_id": fare_id, "base_price_cents": fare["base_price_cents"]}), 200
    return jsonify({"detail": "Fare not found."}), 404
