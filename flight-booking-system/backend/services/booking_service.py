import hashlib
import json
import time
import uuid
from datetime import datetime, timezone

from config import Config
from models.validators import format_local_dt, generate_pnr, generate_ticket_number, is_valid_email
from storage.json_store import JsonStore


class BookingService:
    def __init__(self, store: JsonStore) -> None:
        self.store = store

    def hold_seats(self, flight_id: str, seat_ids: list[str], holder_id: str) -> tuple[dict, int]:
        if not holder_id or len(holder_id) < 8:
            return {"detail": "Invalid holder_id."}, 400
        if not seat_ids:
            return {"detail": "At least one seat_id is required."}, 400

        flights = self.store.read("flights", default=[])
        flight = next((f for f in flights if f["id"] == flight_id), None)
        if not flight:
            return {"detail": "Flight not found."}, 404

        seats_by_id = {s["id"]: s for s in flight["seats"]}
        for sid in seat_ids:
            seat = seats_by_id.get(sid)
            if not seat:
                return {"detail": "Seat not found."}, 404
            if seat["status"] != "AVAILABLE":
                return {"detail": f"Seat {seat['seat_number']} is not available."}, 409

        now = time.time()
        expires_at = now + Config.SEAT_HOLD_TTL_SECONDS

        lock = self.store.get_lock("holds")
        with lock:
            holds = self.store.read("holds", default={})
            holds = {k: v for k, v in holds.items() if v.get("expires_at", 0) > now}

            for sid in seat_ids:
                key = f"{flight_id}:{sid}"
                existing = holds.get(key)
                if existing and existing["holder_id"] != holder_id:
                    seat_num = seats_by_id[sid]["seat_number"]
                    return {"detail": f"Seat {seat_num} is currently held by another traveler."}, 409

            for sid in seat_ids:
                holds[f"{flight_id}:{sid}"] = {"holder_id": holder_id, "expires_at": expires_at}
            self.store.write("holds", holds)

        return {
            "flight_id": flight_id,
            "holder_id": holder_id,
            "held_seat_ids": seat_ids,
            "expires_in_seconds": Config.SEAT_HOLD_TTL_SECONDS,
        }, 200

    def release_hold(self, flight_id: str, seat_id: str, holder_id: str) -> dict:
        lock = self.store.get_lock("holds")
        with lock:
            holds = self.store.read("holds", default={})
            key = f"{flight_id}:{seat_id}"
            existing = holds.get(key)
            if existing and existing["holder_id"] == holder_id:
                del holds[key]
                self.store.write("holds", holds)
                return {"released": True}
        return {"released": False}

    def validate_promo(self, code: str, subtotal_cents: int) -> dict:
        now = datetime.now(timezone.utc)
        promos = self.store.read("promo_codes", default=[])
        promo = next((p for p in promos if p["code"] == (code or "").strip().upper()), None)
        if not promo or not promo["is_active"]:
            return {"valid": False, "code": code.upper(), "discount_cents": 0, "message": "Invalid promo code."}
        if not (datetime.fromisoformat(promo["valid_from"]) <= now <= datetime.fromisoformat(promo["valid_until"])):
            return {"valid": False, "code": promo["code"], "discount_cents": 0, "message": "Promo code expired."}
        if promo["max_uses"] is not None and promo["current_uses"] >= promo["max_uses"]:
            return {"valid": False, "code": promo["code"], "discount_cents": 0, "message": "Promo usage limit reached."}
        if subtotal_cents < promo["min_spend_cents"]:
            return {"valid": False, "code": promo["code"], "discount_cents": 0, "message": f"Minimum spend ${promo['min_spend_cents']/100:.2f} required."}

        discount = self._calc_discount(promo, subtotal_cents)
        return {"valid": True, "code": promo["code"], "discount_cents": discount, "message": f"Promo applied: -${discount/100:.2f}"}

    @staticmethod
    def _calc_discount(promo: dict, subtotal_cents: int) -> int:
        if promo["discount_type"] == "PERCENT":
            d = (subtotal_cents * promo["discount_value"]) // 100
            if promo.get("max_discount_cents") is not None:
                d = min(d, promo["max_discount_cents"])
            return min(d, subtotal_cents)
        return min(promo["discount_value"], subtotal_cents)

    def confirm_booking(self, payload: dict, idempotency_key: str, user_id: str | None = None) -> tuple[dict, int]:
        if not idempotency_key or len(idempotency_key.strip()) < 8:
            return {"detail": "Missing or invalid Idempotency-Key header."}, 400
        if not is_valid_email(payload.get("contact_email", "")):
            return {"detail": "Valid contact_email is required."}, 400

        req_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        idem_store = self.store.read("idempotency", default={})
        if idempotency_key in idem_store:
            rec = idem_store[idempotency_key]
            if rec["request_hash"] != req_hash:
                return {"detail": "Idempotency-Key already used with a different payload."}, 409
            return rec["response_body"], 201

        holder_id = payload.get("holder_id", "")
        passengers = payload.get("passengers", [])
        segments = payload.get("segments", [])
        if not passengers or not segments:
            return {"detail": "Passengers and segments are required."}, 400

        now = time.time()
        with self.store.get_lock("flights"), self.store.get_lock("holds"):
            flights = self.store.read("flights", default=[])
            holds = self.store.read("holds", default={})
            airports = {a["iata_code"]: a for a in self.store.read("airports", default=[])}

            flights_by_id = {f["id"]: f for f in flights}
            subtotal_cents = 0
            booked_segments = []

            for seg in segments:
                pax_idx = seg["passenger_index"]
                if pax_idx < 0 or pax_idx >= len(passengers):
                    return {"detail": "Invalid passenger_index."}, 400

                flight = flights_by_id.get(seg["flight_id"])
                if not flight or flight["status"] == "CANCELLED":
                    return {"detail": "Flight not available."}, 409

                fare = next((fr for fr in flight["fares"] if fr["id"] == seg["fare_id"]), None)
                if not fare:
                    return {"detail": "Invalid fare selection."}, 404

                seat = None
                if seg.get("seat_id"):
                    seat = next((s for s in flight["seats"] if s["id"] == seg["seat_id"]), None)
                    if not seat or seat["status"] != "AVAILABLE":
                        return {"detail": "Selected seat is no longer available."}, 409
                    hold_rec = holds.get(f"{flight['id']}:{seat['id']}")
                    if not hold_rec or hold_rec["holder_id"] != holder_id or hold_rec["expires_at"] <= now:
                        return {"detail": f"Seat hold expired for {seat['seat_number']}. Please re-select."}, 409

                seg_price = fare["base_price_cents"] + (seat["surcharge_cents"] if seat else 0)
                subtotal_cents += seg_price
                booked_segments.append((flight, fare, seat, passengers[pax_idx], seg_price))

            discount_cents = 0
            promo_code = payload.get("promo_code")
            if promo_code:
                promo_res = self.validate_promo(promo_code, subtotal_cents)
                if not promo_res["valid"]:
                    return {"detail": promo_res["message"]}, 400
                discount_cents = promo_res["discount_cents"]
                promos = self.store.read("promo_codes", default=[])
                for p in promos:
                    if p["code"] == promo_res["code"]:
                        p["current_uses"] += 1
                self.store.write("promo_codes", promos)

            total_cents = max(0, subtotal_cents - discount_cents)

            segment_details = []
            for flight, fare, seat, pax, seg_price in booked_segments:
                if seat:
                    seat["status"] = "BOOKED"
                    holds.pop(f"{flight['id']}:{seat['id']}", None)

                orig_tz = airports.get(flight["origin_code"], {}).get("timezone", "UTC")
                dest_tz = airports.get(flight["dest_code"], {}).get("timezone", "UTC")
                segment_details.append(
                    {
                        "segment_id": str(uuid.uuid4()),
                        "flight_id": flight["id"],
                        "flight_number": flight["flight_number"],
                        "airline_code": flight["airline_code"],
                        "origin_code": flight["origin_code"],
                        "dest_code": flight["dest_code"],
                        "departure_local": format_local_dt(flight["departure_utc"], orig_tz),
                        "arrival_local": format_local_dt(flight["arrival_utc"], dest_tz),
                        "cabin_class": fare["cabin_class"],
                        "fare_name": fare["fare_name"],
                        "passenger_name": f"{pax['first_name'].strip()} {pax['last_name'].strip()}",
                        "seat_id": seat["id"] if seat else None,
                        "seat_number": seat["seat_number"] if seat else None,
                        "ticket_number": generate_ticket_number(),
                        "segment_price_cents": seg_price,
                        "is_refundable": fare["is_refundable"],
                        "change_fee_cents": fare["change_fee_cents"],
                        "is_active": True,
                    }
                )

            self.store.write("flights", flights)
            self.store.write("holds", holds)

        pnr = generate_pnr()
        booking = {
            "booking_id": str(uuid.uuid4()),
            "pnr": pnr,
            "user_id": user_id,
            "contact_email": payload["contact_email"].strip(),
            "contact_phone": payload.get("contact_phone", "").strip(),
            "status": "CONFIRMED",
            "subtotal_cents": subtotal_cents,
            "discount_cents": discount_cents,
            "total_amount_cents": total_cents,
            "currency": "USD",
            "passengers": passengers,
            "segments": segment_details,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }

        bookings = self.store.read("bookings", default=[])
        bookings.append(booking)
        self.store.write("bookings", bookings)

        payments = self.store.read("payments", default=[])
        payments.append(
            {
                "id": str(uuid.uuid4()),
                "booking_id": booking["booking_id"],
                "pnr": pnr,
                "provider": payload.get("payment_provider", "MOCK"),
                "amount_cents": total_cents,
                "currency": "USD",
                "status": "SUCCEEDED",
                "created_at": booking["created_at"],
            }
        )
        self.store.write("payments", payments)

        idem_store[idempotency_key] = {"request_hash": req_hash, "response_body": booking}
        self.store.write("idempotency", idem_store)

        return booking, 201

    def lookup_booking(self, pnr: str, last_name: str) -> tuple[dict, int]:
        bookings = self.store.read("bookings", default=[])
        target = (pnr or "").strip().upper()
        ln = (last_name or "").strip().lower()
        booking = next((b for b in bookings if b["pnr"] == target), None)
        if not booking or not any(p["last_name"].strip().lower() == ln for p in booking["passengers"]):
            return {"detail": "Booking not found for that PNR and last name."}, 404
        return booking, 200

    def cancel_booking(self, pnr: str, last_name: str) -> tuple[dict, int]:
        bookings = self.store.read("bookings", default=[])
        target = (pnr or "").strip().upper()
        ln = (last_name or "").strip().lower()
        booking = next((b for b in bookings if b["pnr"] == target), None)
        if not booking or not any(p["last_name"].strip().lower() == ln for p in booking["passengers"]):
            return {"detail": "Booking not found."}, 404
        if booking["status"] in ("CANCELLED", "REFUNDED"):
            return {"detail": "Booking is already cancelled."}, 409

        cancellation_fee = 0
        refundable_total = 0
        seat_ids_to_release = set()

        for seg in booking["segments"]:
            if seg.get("is_refundable"):
                fee = min(seg.get("change_fee_cents", 0), seg["segment_price_cents"])
                cancellation_fee += fee
                refundable_total += seg["segment_price_cents"] - fee
            else:
                cancellation_fee += seg["segment_price_cents"]
            seg["is_active"] = False
            if seg.get("seat_id"):
                seat_ids_to_release.add((seg["flight_id"], seg["seat_id"]))

        refund_amount = max(0, min(refundable_total, booking["total_amount_cents"]))
        booking["status"] = "REFUNDED" if refund_amount > 0 else "CANCELLED"
        self.store.write("bookings", bookings)

        if seat_ids_to_release:
            with self.store.get_lock("flights"):
                flights = self.store.read("flights", default=[])
                for f in flights:
                    for s in f["seats"]:
                        if (f["id"], s["id"]) in seat_ids_to_release:
                            s["status"] = "AVAILABLE"
                self.store.write("flights", flights)

        return {
            "pnr": booking["pnr"],
            "status": booking["status"],
            "refund_amount_cents": refund_amount,
            "cancellation_fee_cents": cancellation_fee,
            "currency": booking["currency"],
            "message": "Booking cancelled and seats released." if refund_amount == 0 else "Booking cancelled and refund initiated.",
        }, 200
