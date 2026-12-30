from functools import wraps
import time
import threading
from flask import current_app, g, jsonify, request

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, list[float]] = {}


def get_optional_token_payload() -> dict | None:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    return current_app.auth_service.verify_token(token)


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        payload = get_optional_token_payload()
        if not payload:
            return jsonify({"detail": "Authentication required."}), 401
        g.user_id = payload["sub"]
        g.user_role = payload["role"]
        return fn(*args, **kwargs)
    return wrapper


def require_admin(fn):
    @wraps(fn)
    @require_auth
    def wrapper(*args, **kwargs):
        if g.user_role != "ADMIN":
            return jsonify({"detail": "Admin privileges required."}), 403
        return fn(*args, **kwargs)
    return wrapper


def rate_limit(max_requests: int = 60, window_seconds: int = 60):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            ip = request.remote_addr or "unknown"
            key = f"{request.endpoint}:{ip}"
            now = time.time()
            with _RATE_LOCK:
                timestamps = [t for t in _RATE_BUCKETS.get(key, []) if now - t < window_seconds]
                if len(timestamps) >= max_requests:
                    return jsonify({"detail": "Too many requests. Please slow down."}), 429
                timestamps.append(now)
                _RATE_BUCKETS[key] = timestamps
            return fn(*args, **kwargs)
        return wrapper
    return decorator

