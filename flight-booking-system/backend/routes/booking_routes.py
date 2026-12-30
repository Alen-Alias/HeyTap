from flask import Blueprint, current_app, g, jsonify, request

from middleware.auth_middleware import get_optional_token_payload, require_auth

booking_bp = Blueprint("bookings", __name__, url_prefix="/api/v1/bookings")


@booking_bp.post("/promo/validate")
def validate_promo():
    data = request.get_json(silent=True) or {}
    res = current_app.booking_service.validate_promo(
        code=data.get("code", ""),
        subtotal_cents=int(data.get("subtotal_cents", 0)),
    )
    return jsonify(res), 200


@booking_bp.post("/confirm")
def confirm_booking():
    payload = request.get_json(silent=True) or {}
    idem_key = request.headers.get("Idempotency-Key", "")
    user_payload = get_optional_token_payload()
    user_id = user_payload["sub"] if user_payload else None
    body, status = current_app.booking_service.confirm_booking(payload, idem_key, user_id=user_id)
    return jsonify(body), status


@booking_bp.get("/lookup")
def lookup_booking():
    pnr = request.args.get("pnr", "")
    last_name = request.args.get("last_name", "")
    body, status = current_app.booking_service.lookup_booking(pnr, last_name)
    return jsonify(body), status


@booking_bp.post("/<pnr>/cancel")
def cancel_booking(pnr: str):
    last_name = request.args.get("last_name", "")
    body, status = current_app.booking_service.cancel_booking(pnr, last_name)
    return jsonify(body), status


@booking_bp.get("/my")
@require_auth
def my_bookings():
    bookings = current_app.store.read("bookings", default=[])
    mine = [
        {
            "booking_id": b["booking_id"],
            "pnr": b["pnr"],
            "status": b["status"],
            "total_amount_cents": b["total_amount_cents"],
            "currency": b["currency"],
            "created_at": b["created_at"],
            "routes": list({f"{s['origin_code']}-{s['dest_code']}" for s in b.get("segments", [])}),
        }
        for b in bookings
        if b.get("user_id") == g.user_id
    ]
    mine.sort(key=lambda x: x["created_at"], reverse=True)
    return jsonify(mine), 200

