from datetime import datetime
import re
import secrets
from zoneinfo import ZoneInfo

PNR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def generate_pnr() -> str:
    return "".join(secrets.choice(PNR_ALPHABET) for _ in range(6))


def generate_ticket_number() -> str:
    return "176-" + "".join(secrets.choice("0123456789") for _ in range(10))


def is_valid_email(email: str) -> bool:
    return bool(email and EMAIL_RE.match(email.strip()))


def format_local_dt(iso_utc: str, tz_name: str) -> str:
    dt = datetime.fromisoformat(iso_utc)
    return dt.astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d %H:%M %Z")


def duration_minutes(dep_iso: str, arr_iso: str) -> int:
    dep = datetime.fromisoformat(dep_iso)
    arr = datetime.fromisoformat(arr_iso)
    return max(0, int((arr - dep).total_seconds() // 60))

