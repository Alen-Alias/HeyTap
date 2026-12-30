import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

import pytest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import create_app


@pytest.fixture()
def client(tmp_path):
    app = create_app(data_dir=str(tmp_path))
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_search_seat_hold_conflict_idempotent_booking_cancel_and_csv(client):
    dep_date = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%d")

    search_res = client.post(
        "/api/v1/flights/search",
        json={
            "trip_type": "ONE_WAY",
            "legs": [{"origin": "JFK", "destination": "LHR", "departure_date": dep_date}],
            "adults": 1,
            "cabin_class": "ECONOMY",
            "sort_by": "cheapest",
        },
    )
    assert search_res.status_code == 200
    flights = search_res.get_json()["results_by_leg"][0]["flights"]
    assert len(flights) >= 1
    flight = flights[0]
    flex_fare = next(f for f in flight["fares"] if f["is_refundable"])

    seat_map = client.get(f"/api/v1/flights/{flight['flight_id']}/seats").get_json()
    eco_seat = next(s for s in seat_map["seats"] if s["cabin_class"] == "ECONOMY" and s["effective_status"] == "AVAILABLE")

    hold_a = client.post(
        "/api/v1/flights/holds",
        json={"flight_id": flight["flight_id"], "seat_ids": [eco_seat["id"]], "holder_id": "holder-alpha-1234"},
    )
    assert hold_a.status_code == 200

    hold_b = client.post(
        "/api/v1/flights/holds",
        json={"flight_id": flight["flight_id"], "seat_ids": [eco_seat["id"]], "holder_id": "holder-bravo-5678"},
    )
    assert hold_b.status_code == 409

    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "jane.doe@heytap.com",
            "password": "Password123!",
            "first_name": "Jane",
            "last_name": "Doe",
        },
    )
    assert reg.status_code == 201
    token = reg.get_json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {token}"}

    idem_key = str(uuid.uuid4())
    confirm_payload = {
        "holder_id": "holder-alpha-1234",
        "contact_email": "jane.doe@heytap.com",
        "contact_phone": "+15550100",
        "passengers": [
            {
                "first_name": "Jane",
                "last_name": "Doe",
                "passenger_type": "ADULT",
                "date_of_birth": "1992-05-14",
                "meal_preference": "VEGETARIAN",
            }
        ],
        "segments": [
            {
                "flight_id": flight["flight_id"],
                "fare_id": flex_fare["id"],
                "passenger_index": 0,
                "seat_id": eco_seat["id"],
            }
        ],
        "promo_code": "FLY10",
    }
    res1 = client.post(
        "/api/v1/bookings/confirm",
        json=confirm_payload,
        headers={**auth_headers, "Idempotency-Key": idem_key},
    )
    assert res1.status_code == 201
    booking = res1.get_json()
    pnr = booking["pnr"]
    assert len(pnr) == 6
    assert booking["discount_cents"] > 0

    res2 = client.post(
        "/api/v1/bookings/confirm",
        json=confirm_payload,
        headers={**auth_headers, "Idempotency-Key": idem_key},
    )
    assert res2.status_code == 201
    assert res2.get_json()["pnr"] == pnr

    csv_res = client.get("/api/v1/exports/bookings.csv", headers=auth_headers)
    assert csv_res.status_code == 200
    csv_text = csv_res.get_data(as_text=True)
    assert pnr in csv_text
    assert "password" not in csv_text.lower()

    lookup = client.get(f"/api/v1/bookings/lookup?pnr={pnr}&last_name=Doe")
    assert lookup.status_code == 200

    cancel = client.post(f"/api/v1/bookings/{pnr}/cancel?last_name=Doe")
    assert cancel.status_code == 200
    assert cancel.get_json()["status"] == "REFUNDED"
    assert cancel.get_json()["refund_amount_cents"] > 0
