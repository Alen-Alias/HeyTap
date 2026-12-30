import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timezone
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from models.validators import is_valid_email
from storage.json_store import JsonStore


class AuthService:
    def __init__(self, store: JsonStore, secret_key: str) -> None:
        self.store = store
        self.secret_key = secret_key.encode("utf-8")

    def create_token(self, user_id: str, role: str) -> str:
        payload = {"sub": user_id, "role": role, "exp": int(time.time()) + Config.TOKEN_TTL_SECONDS}
        b64 = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
        sig = hmac.new(self.secret_key, b64.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{b64}.{sig}"

    def verify_token(self, token: str) -> dict | None:
        try:
            b64, sig = token.split(".", 1)
            expected = hmac.new(self.secret_key, b64.encode("ascii"), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(sig, expected):
                return None
            payload = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
            if payload.get("exp", 0) < time.time():
                return None
            return payload
        except Exception:
            return None

    def register(self, email: str, password: str, first_name: str, last_name: str, phone: str = "") -> tuple[dict, int]:
        email = (email or "").strip().lower()
        if not is_valid_email(email):
            return {"detail": "Invalid email address."}, 400
        if not password or len(password) < 8:
            return {"detail": "Password must be at least 8 characters."}, 400
        if not first_name or not last_name:
            return {"detail": "First name and last name are required."}, 400

        users = self.store.read("users", default=[])
        if any(u["email"] == email for u in users):
            return {"detail": "Email already registered."}, 409

        user = {
            "id": str(uuid.uuid4()),
            "email": email,
            "password_hash": generate_password_hash(password),
            "first_name": first_name.strip(),
            "last_name": last_name.strip(),
            "phone": (phone or "").strip(),
            "role": "CUSTOMER",
            "saved_travelers": [],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        users.append(user)
        self.store.write("users", users)
        token = self.create_token(user["id"], user["role"])
        return {"access_token": token, "user": self._public_user(user)}, 201

    def login(self, email: str, password: str) -> tuple[dict, int]:
        email = (email or "").strip().lower()
        users = self.store.read("users", default=[])
        user = next((u for u in users if u["email"] == email), None)
        if not user or not check_password_hash(user["password_hash"], password or ""):
            return {"detail": "Invalid email or password."}, 401
        token = self.create_token(user["id"], user["role"])
        return {"access_token": token, "user": self._public_user(user)}, 200

    def get_user_by_id(self, user_id: str) -> dict | None:
        users = self.store.read("users", default=[])
        user = next((u for u in users if u["id"] == user_id), None)
        return self._public_user(user) if user else None

    @staticmethod
    def _public_user(user: dict) -> dict:
        return {
            "id": user["id"],
            "email": user["email"],
            "first_name": user["first_name"],
            "last_name": user["last_name"],
            "phone": user.get("phone", ""),
            "role": user["role"],
        }

