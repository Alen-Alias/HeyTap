import time

from models.validators import duration_minutes, format_local_dt
from storage.json_store import JsonStore


class FlightService:
    def __init__(self, store: JsonStore) -> None:
        self.store = store

    def list_airports(self) -> list[dict]:
        return sorted(self.store.read("airports", default=[]), key=lambda a: a["city"])

    def search_flights(self, payload: dict) -> dict:
        trip_type = payload.get("trip_type", "ONE_WAY")
        legs = payload.get("legs", [])
        adults = int(payload.get("adults", 1))
        children = int(payload.get("children", 0))
        infants = int(payload.get("infants", 0))
        cabin = payload.get("cabin_class", "ECONOMY")
        max_price = payload.get("max_price_cents")
        refundable_only = bool(payload.get("refundable_only", False))
        airlines_filter = {a.upper() for a in payload["airlines"]} if payload.get("airlines") else None
        sort_by = payload.get("sort_by", "best")

        required_seats = adults + children
        airports = {a["iata_code"]: a for a in self.store.read("airports", default=[])}
        airlines = {a["iata_code"]: a for a in self.store.read("airlines", default=[])}
        flights = self.store.read("flights", default=[])
        holds = self._active_holds()

        results_by_leg = []
        for idx, leg in enumerate(legs):
            origin = leg["origin"].upper()
            dest = leg["destination"].upper()
            dep_date = leg["departure_date"]
            leg_flights = []

            for f in flights:
                if f["origin_code"] != origin or f["dest_code"] != dest:
                    continue
                if f["status"] not in ("SCHEDULED", "DELAYED"):
                    continue
                if not f["departure_utc"].startswith(dep_date):
                    continue
                if airlines_filter and f["airline_code"] not in airlines_filter:
                    continue

                avail_seats = sum(
                    1
                    for s in f["seats"]
                    if s["cabin_class"] == cabin
                    and s["status"] == "AVAILABLE"
                    and f"{f['id']}:{s['id']}" not in holds
                )
                if avail_seats < required_seats:
                    continue

                fares = [fr for fr in f["fares"] if fr["cabin_class"] == cabin]
                if refundable_only:
                    fares = [fr for fr in fares if fr["is_refundable"]]
                if max_price is not None:
                    fares = [fr for fr in fares if fr["base_price_cents"] <= int(max_price)]
                if not fares:
                    continue

                fares.sort(key=lambda x: x["base_price_cents"])
                orig_ap = airports.get(f["origin_code"], {"city": f["origin_code"], "timezone": "UTC"})
                dest_ap = airports.get(f["dest_code"], {"city": f["dest_code"], "timezone": "UTC"})
                airline_obj = airlines.get(f["airline_code"], {"name": f["airline_code"]})

                leg_flights.append(
                    {
                        "flight_id": f["id"],
                        "flight_number": f["flight_number"],
                        "airline_code": f["airline_code"],
                        "airline_name": airline_obj["name"],
                        "origin_code": f["origin_code"],
                        "origin_city": orig_ap["city"],
                        "origin_timezone": orig_ap["timezone"],
                        "dest_code": f["dest_code"],
                        "dest_city": dest_ap["city"],
                        "dest_timezone": dest_ap["timezone"],
                        "departure_utc": f["departure_utc"],
                        "arrival_utc": f["arrival_utc"],
                        "departure_local": format_local_dt(f["departure_utc"], orig_ap["timezone"]),
                        "arrival_local": format_local_dt(f["arrival_utc"], dest_ap["timezone"]),
                        "duration_minutes": duration_minutes(f["departure_utc"], f["arrival_utc"]),
                        "aircraft_type": f["aircraft_type"],
                        "status": f["status"],
                        "available_seats": avail_seats,
                        "fares": fares,
                    }
                )

            if sort_by == "cheapest":
                leg_flights.sort(key=lambda x: x["fares"][0]["base_price_cents"])
            elif sort_by == "fastest":
                leg_flights.sort(key=lambda x: x["duration_minutes"])
            else:
                leg_flights.sort(key=lambda x: x["fares"][0]["base_price_cents"] + x["duration_minutes"] * 50)

            results_by_leg.append(
                {
                    "leg_index": idx,
                    "origin": origin,
                    "destination": dest,
                    "departure_date": dep_date,
                    "flights": leg_flights,
                }
            )

        return {
            "trip_type": trip_type,
            "total_passengers": adults + children + infants,
            "results_by_leg": results_by_leg,
        }

    def get_seat_map(self, flight_id: str, holder_id: str | None = None) -> tuple[dict, int]:
        flights = self.store.read("flights", default=[])
        flight = next((f for f in flights if f["id"] == flight_id), None)
        if not flight:
            return {"detail": "Flight not found."}, 404

        holds = self._active_holds()
        seat_items = []
        for s in flight["seats"]:
            hold_info = holds.get(f"{flight_id}:{s['id']}")
            effective_status = s["status"]
            held_by_me = False
            if s["status"] == "AVAILABLE" and hold_info:
                effective_status = "HELD"
                held_by_me = holder_id is not None and hold_info["holder_id"] == holder_id

            seat_items.append(
                {
                    **s,
                    "effective_status": effective_status,
                    "held_by_me": held_by_me,
                }
            )

        return {
            "flight_id": flight["id"],
            "flight_number": flight["flight_number"],
            "aircraft_type": flight["aircraft_type"],
            "seats": seat_items,
        }, 200

    def _active_holds(self) -> dict:
        now = time.time()
        raw = self.store.read("holds", default={})
        return {k: v for k, v in raw.items() if v.get("expires_at", 0) > now}
