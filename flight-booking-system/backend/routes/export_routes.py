from flask import Blueprint, Response, current_app, g

from exports.csv_exporter import (
    export_flight_bookings_csv,
    export_payments_csv,
    export_users_csv,
)
from middleware.auth_middleware import require_admin, require_auth

export_bp = Blueprint("exports", __name__, url_prefix="/api/v1/exports")


def _csv_response(content: str, filename: str) -> Response:
    return Response(
        content,
        status=200,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@export_bp.get("/bookings.csv")
@require_auth
def download_bookings_csv():
    bookings = current_app.store.read("bookings", default=[])
    if g.user_role != "ADMIN":
        bookings = [b for b in bookings if b.get("user_id") == g.user_id]
    return _csv_response(export_flight_bookings_csv(bookings), "heytap_flight_bookings.csv")


@export_bp.get("/payments.csv")
@require_admin
def download_payments_csv():
    payments = current_app.store.read("payments", default=[])
    return _csv_response(export_payments_csv(payments), "heytap_payments.csv")


@export_bp.get("/users.csv")
@require_admin
def download_users_csv():
    users = current_app.store.read("users", default=[])
    return _csv_response(export_users_csv(users), "heytap_users.csv")

