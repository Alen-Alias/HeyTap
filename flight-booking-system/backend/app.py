import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, jsonify

from config import Config
from routes.admin_routes import admin_bp
from routes.auth_routes import auth_bp
from routes.booking_routes import booking_bp
from routes.export_routes import export_bp
from routes.flight_routes import flight_bp
from services.auth_service import AuthService
from services.booking_service import BookingService
from services.flight_service import FlightService
from storage.json_store import JsonStore
from storage.seed_data import ensure_seed_data


def create_app(data_dir: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)

    store = JsonStore(data_dir or Config.DATA_DIR)
    ensure_seed_data(store)

    app.store = store
    app.auth_service = AuthService(store, Config.SECRET_KEY)
    app.flight_service = FlightService(store)
    app.booking_service = BookingService(store)

    app.register_blueprint(auth_bp)
    app.register_blueprint(flight_bp)
    app.register_blueprint(booking_bp)
    app.register_blueprint(export_bp)
    app.register_blueprint(admin_bp)

    @app.after_request
    def add_cors_headers(response):
        response.headers["Access-Control-Allow-Origin"] = "*"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
        response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, Idempotency-Key"
        return response

    @app.route("/api/v1/<path:_any>", methods=["OPTIONS"])
    def cors_preflight(_any):
        return ("", 204)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "service": Config.APP_NAME}), 200

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=False)
