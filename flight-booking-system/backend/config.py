import os


class Config:
    """Centralized configuration for HeyTap Flight Booking Flask backend."""

    APP_NAME = "HeyTap Flight Booking"
    SECRET_KEY = os.environ.get("HEYTAP_SECRET_KEY", "dev-only-change-in-production-secret")
    DATA_DIR = os.environ.get(
        "HEYTAP_DATA_DIR",
        os.path.join(os.path.dirname(__file__), "storage", "data"),
    )
    SEAT_HOLD_TTL_SECONDS = 600  # 10 minutes
    TOKEN_TTL_SECONDS = 3600 * 12  # 12 hours
