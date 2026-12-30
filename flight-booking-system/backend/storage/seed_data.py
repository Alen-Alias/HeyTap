from datetime import datetime, timedelta, timezone
import uuid
from werkzeug.security import generate_password_hash

from storage.json_store import JsonStore


def build_seats(flight_id: str, rows: int = 10) -> list[dict]:
    seats = []
    for r in range(1, rows + 1):
        cabin = "BUSINESS" if r <= 2 else ("PREMIUM_ECONOMY" if r <= 4 else "ECONOMY")
        for col in ("A", "B", "C", "D", "E", "F"):
            pos = "WINDOW" if col in ("A", "F") else ("AISLE" if col in ("C", "D") else "MIDDLE")
            extra = r in (5, 10)
            surcharge = 4500 if extra else (1800 if pos == "WINDOW" and r > 4 else 0)
            seats.append(
                {
                    "id": f"{flight_id}-{r}{col}",
                    "flight_id": flight_id,
                    "seat_number": f"{r}{col}",
                    "cabin_class": cabin,
                    "seat_position": pos,
                    "is_extra_legroom": extra,
                    "surcharge_cents": surcharge,
                    "status": "AVAILABLE",
                }
            )
    return seats


def ensure_seed_data(store: JsonStore) -> None:
    """Populate initial JSON datasets if they do not yet exist."""
    if not store.read("airports"):
        store.write(
            "airports",
            [
                {"iata_code": "JFK", "name": "John F. Kennedy International", "city": "New York", "country": "USA", "timezone": "America/New_York"},
                {"iata_code": "LHR", "name": "London Heathrow", "city": "London", "country": "UK", "timezone": "Europe/London"},
                {"iata_code": "DXB", "name": "Dubai International", "city": "Dubai", "country": "UAE", "timezone": "Asia/Dubai"},
                {"iata_code": "BOM", "name": "Chhatrapati Shivaji Maharaj Intl", "city": "Mumbai", "country": "India", "timezone": "Asia/Kolkata"},
                {"iata_code": "DEL", "name": "Indira Gandhi International", "city": "New Delhi", "country": "India", "timezone": "Asia/Kolkata"},
                {"iata_code": "SIN", "name": "Singapore Changi", "city": "Singapore", "country": "Singapore", "timezone": "Asia/Singapore"},
            ],
        )

    if not store.read("airlines"):
        store.write(
            "airlines",
            [
                {"iata_code": "BA", "name": "British Airways"},
                {"iata_code": "AA", "name": "American Airlines"},
                {"iata_code": "EK", "name": "Emirates"},
                {"iata_code": "AI", "name": "Air India"},
                {"iata_code": "SQ", "name": "Singapore Airlines"},
            ],
        )

    if not store.read("promo_codes"):
        now = datetime.now(timezone.utc)
        store.write(
            "promo_codes",
            [
                {
                    "code": "FLY10",
                    "discount_type": "PERCENT",
                    "discount_value": 10,
                    "max_discount_cents": 15000,
                    "min_spend_cents": 10000,
                    "valid_from": (now - timedelta(days=1)).isoformat(),
                    "valid_until": (now + timedelta(days=365)).isoformat(),
                    "max_uses": 1000,
                    "current_uses": 0,
                    "is_active": True,
                },
                {
                    "code": "HEYTAP50",
                    "discount_type": "FIXED",
                    "discount_value": 5000,
                    "max_discount_cents": None,
                    "min_spend_cents": 25000,
                    "valid_from": (now - timedelta(days=1)).isoformat(),
                    "valid_until": (now + timedelta(days=365)).isoformat(),
                    "max_uses": 500,
                    "current_uses": 0,
                    "is_active": True,
                },
            ],
        )

    if not store.read("flights"):
        base_day = (datetime.now(timezone.utc) + timedelta(days=2)).replace(hour=0, minute=0, second=0, microsecond=0)
        ret_day = base_day + timedelta(days=5)
        raw_flights = [
            ("flt-ba178", "BA178", "BA", "JFK", "LHR", base_day + timedelta(hours=18, minutes=30), base_day + timedelta(hours=25, minutes=35), "Boeing 777-300ER"),
            ("flt-aa100", "AA100", "AA", "JFK", "LHR", base_day + timedelta(hours=21, minutes=0), base_day + timedelta(hours=28, minutes=5), "Boeing 787-9"),
            ("flt-ek202", "EK202", "EK", "JFK", "DXB", base_day + timedelta(hours=23, minutes=0), base_day + timedelta(hours=35, minutes=45), "Airbus A380"),
            ("flt-ai102", "AI102", "AI", "JFK", "DEL", base_day + timedelta(hours=14, minutes=15), base_day + timedelta(hours=28, minutes=30), "Airbus A350-900"),
            ("flt-ba179", "BA179", "BA", "LHR", "JFK", ret_day + timedelta(hours=11, minutes=15), ret_day + timedelta(hours=19, minutes=40), "Boeing 777-300ER"),
            ("flt-ek501", "EK501", "EK", "BOM", "DXB", base_day + timedelta(hours=4, minutes=30), base_day + timedelta(hours=7, minutes=45), "Boeing 777-300ER"),
        ]
        flights = []
        for fid, fnum, acode, orig, dest, dep, arr, ac in raw_flights:
            flights.append(
                {
                    "id": fid,
                    "flight_number": fnum,
                    "airline_code": acode,
                    "origin_code": orig,
                    "dest_code": dest,
                    "departure_utc": dep.isoformat(),
                    "arrival_utc": arr.isoformat(),
                    "aircraft_type": ac,
                    "status": "SCHEDULED",
                    "fares": [
                        {"id": f"{fid}-eco-saver", "cabin_class": "ECONOMY", "fare_name": "Saver", "base_price_cents": 45000, "currency": "USD", "checked_bag_kg": 20, "cabin_bag_kg": 7, "is_refundable": False, "change_fee_cents": 12000},
                        {"id": f"{fid}-eco-flex", "cabin_class": "ECONOMY", "fare_name": "Flex", "base_price_cents": 58000, "currency": "USD", "checked_bag_kg": 30, "cabin_bag_kg": 10, "is_refundable": True, "change_fee_cents": 0},
                        {"id": f"{fid}-prem", "cabin_class": "PREMIUM_ECONOMY", "fare_name": "Standard", "base_price_cents": 92000, "currency": "USD", "checked_bag_kg": 35, "cabin_bag_kg": 10, "is_refundable": True, "change_fee_cents": 5000},
                        {"id": f"{fid}-biz", "cabin_class": "BUSINESS", "fare_name": "Business Plus", "base_price_cents": 215000, "currency": "USD", "checked_bag_kg": 40, "cabin_bag_kg": 14, "is_refundable": True, "change_fee_cents": 0},
                    ],
                    "seats": build_seats(fid, rows=10),
                }
            )
        store.write("flights", flights)

    if not store.read("users"):
        store.write(
            "users",
            [
                {
                    "id": str(uuid.uuid4()),
                    "email": "admin@heytap.com",
                    "password_hash": generate_password_hash("AdminPass123!"),
                    "first_name": "HeyTap",
                    "last_name": "Admin",
                    "phone": "+1-555-0100",
                    "role": "ADMIN",
                    "saved_travelers": [],
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
            ],
        )

    for col, default in [("bookings", []), ("payments", []), ("holds", {}), ("idempotency", {})]:
        if store.read(col, default=None) is None:
            store.write(col, default)
