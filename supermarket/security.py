import hashlib
import secrets
import threading
import time
from datetime import datetime
from functools import wraps

from flask import g, jsonify, request
from werkzeug.security import check_password_hash

from .config import LOGIN_MAX_FAILURES, LOGIN_WINDOW, TOKEN_TTL
from .db import q_one

LOGIN_FAILURES = {}
LOGIN_LOCK = threading.Lock()


def now_text():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def login_ok(fn):
    @wraps(fn)
    def wrap(*a, **kw):
        token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
        if not token:
            return jsonify({"status": "error", "message": "未登录或登录已过期，请重新登录"}), 401
        row = q_one(
            "SELECT Username AS username, Role AS role FROM Sessions "
            "WHERE TokenHash = ? AND ExpiresAt > ?",
            [token_hash(token), now_text()],
        )
        if not row:
            return jsonify({"status": "error", "message": "未登录或登录已过期，请重新登录"}), 401
        g.user = row
        return fn(*a, **kw)
    return wrap


def admin_ok(fn):
    @wraps(fn)
    @login_ok
    def wrap(*a, **kw):
        if g.user.get("role") != "管理员":
            return jsonify({"status": "error", "message": "仅管理员可执行此操作"}), 403
        return fn(*a, **kw)
    return wrap


def password_matches(stored, password):
    if stored.startswith(("pbkdf2:", "scrypt:")):
        return check_password_hash(stored, password)
    return secrets.compare_digest(stored, password)


def login_key(username):
    return f"{request.remote_addr or '-'}|{username}"


def login_retry_after(key):
    now = time.monotonic()
    with LOGIN_LOCK:
        times = [t for t in LOGIN_FAILURES.get(key, []) if now - t < LOGIN_WINDOW]
        if times:
            LOGIN_FAILURES[key] = times
        else:
            LOGIN_FAILURES.pop(key, None)
        if len(times) >= LOGIN_MAX_FAILURES:
            return int(LOGIN_WINDOW - (now - times[0])) + 1
    return 0


def record_login_failure(key):
    now = time.monotonic()
    with LOGIN_LOCK:
        times = [t for t in LOGIN_FAILURES.get(key, []) if now - t < LOGIN_WINDOW]
        times.append(now)
        LOGIN_FAILURES[key] = times
        if len(LOGIN_FAILURES) > 10000:
            for stale in [k for k, v in LOGIN_FAILURES.items() if not v or now - v[-1] > LOGIN_WINDOW]:
                LOGIN_FAILURES.pop(stale, None)


def clear_login_failures(key):
    with LOGIN_LOCK:
        LOGIN_FAILURES.pop(key, None)

