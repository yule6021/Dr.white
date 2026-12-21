import secrets
from datetime import datetime

from flask import Blueprint, g, jsonify, request
from werkzeug.security import generate_password_hash

from ..config import TOKEN_TTL
from ..db import q_one, tx
from ..errors import ApiError
from ..security import (
    clear_login_failures, login_key, login_ok, login_retry_after,
    now_text, password_matches, record_login_failure, token_hash,
)
from ..validators import body, text

bp = Blueprint("auth", __name__)


@bp.route("/api/login", methods=["POST"])
def login():
    data = body()
    username = text(data.get("Username"), "用户名", 20)
    password = text(data.get("Password"), "密码", 200, required=False)
    if not password:
        raise ApiError("密码不能为空")

    key = login_key(username)
    retry_after = login_retry_after(key)
    if retry_after:
        resp = jsonify({"status": "error", "message": f"登录失败次数过多，请 {retry_after} 秒后再试"})
        resp.status_code = 429
        resp.headers["Retry-After"] = str(retry_after)
        return resp

    user = q_one("SELECT Username, Password, Role FROM Users WHERE Username = ?", [username])
    ok = bool(user) and password_matches(user["Password"], password)
    if ok and not user["Password"].startswith(("pbkdf2:", "scrypt:")):
        # 兼容旧库中的明文密码，登录成功后自动升级为哈希
        with tx() as cur:
            cur.execute(
                "UPDATE Users SET Password = ? WHERE Username = ?",
                (generate_password_hash(password, method="pbkdf2:sha256"), username),
            )
    if not ok:
        record_login_failure(key)
        raise ApiError("用户名或密码错误", 401)
    clear_login_failures(key)

    token = secrets.token_hex(32)
    expires = (datetime.now() + TOKEN_TTL).strftime("%Y-%m-%d %H:%M:%S")
    with tx() as cur:
        cur.execute("DELETE FROM Sessions WHERE ExpiresAt <= ?", (now_text(),))
        cur.execute(
            "INSERT INTO Sessions (TokenHash, Username, Role, ExpiresAt) VALUES (?, ?, ?, ?)",
            (token_hash(token), user["Username"], user["Role"], expires),
        )
    return jsonify({"status": "success", "token": token, "username": user["Username"], "role": user["Role"]})


@bp.route("/api/logout", methods=["POST"])
@login_ok
def logout():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    with tx() as cur:
        cur.execute("DELETE FROM Sessions WHERE TokenHash = ?", (token_hash(token),))
    return jsonify({"status": "success"})


@bp.route("/api/password", methods=["POST"])
@login_ok
def change_password():
    data = body()
    old_password = text(data.get("OldPassword"), "原密码", 200)
    new_password = text(data.get("NewPassword"), "新密码", 200)
    if len(new_password) < 8:
        raise ApiError("新密码至少需要 8 个字符")
    if new_password == old_password:
        raise ApiError("新密码不能与原密码相同")
    user = q_one("SELECT Password FROM Users WHERE Username = ?", [g.user["username"]])
    if not user or not password_matches(user["Password"], old_password):
        raise ApiError("原密码错误", 400)

    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    with tx() as cur:
        cur.execute(
            "UPDATE Users SET Password = ? WHERE Username = ?",
            (generate_password_hash(new_password, method="pbkdf2:sha256"), g.user["username"]),
        )
        # 保留当前会话，其它设备上的旧会话全部失效
        cur.execute(
            "DELETE FROM Sessions WHERE Username = ? AND TokenHash <> ?",
            (g.user["username"], token_hash(token)),
        )
    return jsonify({"status": "success", "message": "密码修改成功"})


