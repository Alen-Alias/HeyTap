from flask import Blueprint, current_app, g, jsonify, request

from middleware.auth_middleware import require_auth

auth_bp = Blueprint("auth", __name__, url_prefix="/api/v1/auth")


@auth_bp.post("/register")
def register():
    data = request.get_json(silent=True) or {}
    body, status = current_app.auth_service.register(
        email=data.get("email", ""),
        password=data.get("password", ""),
        first_name=data.get("first_name", ""),
        last_name=data.get("last_name", ""),
        phone=data.get("phone", ""),
    )
    return jsonify(body), status


@auth_bp.post("/login")
def login():
    data = request.get_json(silent=True) or {}
    body, status = current_app.auth_service.login(
        email=data.get("email", ""),
        password=data.get("password", ""),
    )
    return jsonify(body), status


@auth_bp.get("/me")
@require_auth
def me():
    user = current_app.auth_service.get_user_by_id(g.user_id)
    if not user:
        return jsonify({"detail": "User not found."}), 404
    return jsonify(user), 200

