import csv
import io


def _to_csv(headers: list[str], rows: list[list]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue()


def export_flight_bookings_csv(bookings: list[dict]) -> str:
    headers = [
        "PNR",
        "Status",
        "Contact Email",
        "Flight Number",
        "Route",
        "Passenger Name",
        "Cabin",
        "Seat",
        "Ticket Number",
        "Total (USD)",
        "Created At (UTC)",
    ]
    rows = []
    for b in bookings:
        for seg in b.get("segments", []):
            rows.append(
                [
                    b["pnr"],
                    b["status"],
                    b["contact_email"],
                    seg["flight_number"],
                    f"{seg['origin_code']}-{seg['dest_code']}",
                    seg["passenger_name"],
                    seg["cabin_class"],
                    seg.get("seat_number") or "Unassigned",
                    seg.get("ticket_number") or "",
                    f"{b['total_amount_cents'] / 100:.2f}",
                    b["created_at"],
                ]
            )
    return _to_csv(headers, rows)


def export_payments_csv(payments: list[dict]) -> str:
    headers = ["Payment ID", "PNR", "Provider", "Amount (USD)", "Currency", "Status", "Created At (UTC)"]
    rows = [
        [
            p["id"],
            p["pnr"],
            p["provider"],
            f"{p['amount_cents'] / 100:.2f}",
            p["currency"],
            p["status"],
            p["created_at"],
        ]
        for p in payments
    ]
    return _to_csv(headers, rows)


def export_users_csv(users: list[dict]) -> str:
    """Export safe user metadata only — never expose password_hash or tokens."""
    headers = ["User ID", "Email", "First Name", "Last Name", "Role", "Created At (UTC)"]
    rows = [
        [u["id"], u["email"], u["first_name"], u["last_name"], u["role"], u["created_at"]]
        for u in users
    ]
    return _to_csv(headers, rows)

