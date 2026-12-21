# 超市货物管理与销售系统后端接口
import hashlib
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime, date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps

try:
    import fcntl
except ImportError:  # Windows 开发环境无 fcntl，部署环境为 Ubuntu
    fcntl = None

from flask import Flask, g, jsonify, request
from waitress import serve
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH") or os.path.join(BASE_DIR, "supermarket.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "sql", "schema.sql")
SCHEMA_VERSION = 3
TOKEN_TTL = timedelta(hours=int(os.environ.get("TOKEN_TTL_HOURS", "12")))

# 反向代理（Caddy/Nginx）部署时设为 1，waitress 才能拿到真实协议和客户端 IP
if os.environ.get("TRUST_PROXY", "0") == "1":
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

PAY_TYPES = ("现金", "微信", "支付宝")

# 登录失败限流：单进程内存实现（与 waitress 单进程部署方式一致）
LOGIN_MAX_FAILURES = max(1, int(os.environ.get("LOGIN_MAX_FAILURES", "5")))
LOGIN_WINDOW = max(1, int(os.environ.get("LOGIN_WINDOW_SECONDS", "300")))
LOGIN_FAILURES = {}
LOGIN_LOCK = threading.Lock()

# 数据库中金额统一以「分」存储，接口层转换为元
MONEY_FIELDS = {
    "PurchasePrice", "SalePrice", "UnitPrice", "SubTotal", "TotalAmount",
    "RefundAmount", "SaleTotal", "RefundTotal",
    "TotalPurchaseCost", "TotalSaleRevenue",
}

# 退款原因分组，restock 为 False 表示退回商品不可上架、自动报损
REASONS = [
    {
        "key": "quality", "label": "质量问题", "tone": "danger",
        "owner": "超市责任", "restock": False,
        "policy": "直接退款，退回商品不再上架，系统自动报损",
        "tags": [
            {"tag": "质量问题", "desc": "变质、异味、异物等"},
            {"tag": "商品破损", "desc": "包装破损、漏液、压坏"},
            {"tag": "临期退货", "desc": "临近或超过保质期"},
        ],
    },
    {
        "key": "mistake", "label": "超市差错", "tone": "warning",
        "owner": "超市责任", "restock": True,
        "policy": "非质量问题，退回商品可重新上架",
        "tags": [{"tag": "少发漏发", "desc": "收银漏装、少给顾客"}],
    },
    {
        "key": "customer", "label": "顾客原因", "tone": "info",
        "owner": "非超市责任", "restock": True,
        "policy": "商品完好，退回后可重新上架",
        "tags": [
            {"tag": "买错商品", "desc": "顾客选错口味、规格或商品"},
            {"tag": "顾客反悔", "desc": "购买后不想要了"},
        ],
    },
]
TAG_INFO = {
    t["tag"]: {"category": x["label"], "restock": x["restock"]}
    for x in REASONS for t in x["tags"]
}
OTHER_CAT = "其他"


class ApiError(Exception):
    def __init__(self, message, code=400):
        self.message = message
        self.code = code


def body():
    if not request.is_json:
        raise ApiError("请求格式必须为 JSON")
    return request.json or {}


def text(value, field, max_len=50, required=True):
    s = str(value).strip() if value is not None else ""
    if required and not s:
        raise ApiError(f"{field}不能为空")
    if len(s) > max_len:
        raise ApiError(f"{field}长度不能超过{max_len}个字符")
    return re.sub(r"[\x00-\x1f\x7f]", "", s)


def money(value, field):
    try:
        num = Decimal(str(value))
    except (TypeError, ValueError):
        raise ApiError(f"{field}必须是数字")
    if not num.is_finite() or num < 0:
        raise ApiError(f"{field}不能为负数")
    return float(num.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def money_cents(value, field):
    """把接口传入的元转换为数据库存储的整数分。"""
    try:
        num = Decimal(str(value))
    except (TypeError, ValueError):
        raise ApiError(f"{field}必须是数字")
    if not num.is_finite() or num < 0:
        raise ApiError(f"{field}不能为负数")
    return int((num * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def integer(value, field, min_value=1):
    try:
        num = int(value)
    except (TypeError, ValueError):
        raise ApiError(f"{field}必须是整数")
    if min_value is not None and num < min_value:
        raise ApiError(f"{field}不能小于{min_value}")
    return num


def flag(value, field):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str) and value.strip().lower() in ("true", "1", "yes"):
        return True
    if isinstance(value, str) and value.strip().lower() in ("false", "0", "no"):
        return False
    raise ApiError(f"{field}必须为布尔值")


def to_date(value, field):
    if value in (None, ""):
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ApiError(f"{field}日期格式应为 YYYY-MM-DD")


def conv(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.strftime("%Y-%m-%d")
    return v


def acquire_db_lock():
    """持有数据库文件锁，防止服务运行期间执行 seed/snapshot。"""
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    if fcntl is None:
        return None
    lock_file = open(DB_PATH + ".lock", "a+")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock_file.close()
        raise RuntimeError("数据库已被另一个服务进程占用，请先停止已有实例")
    return lock_file


def ensure_schema():
    """校验 schema 版本、补齐表结构并清理过期登录会话。"""
    existed = os.path.exists(DB_PATH)
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        schema = f.read()
    conn = sqlite3.connect(DB_PATH, timeout=5)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if existed and version != SCHEMA_VERSION:
            raise RuntimeError(
                f"数据库结构版本不匹配（当前 {version}，需要 {SCHEMA_VERSION}），"
                "请运行 python sql/seed.py 重建数据库"
            )
        conn.executescript(schema)
        if not existed:
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA wal_autocheckpoint = 256")
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.execute(
            "DELETE FROM Sessions WHERE ExpiresAt <= ?",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"),),
        )
        conn.commit()
    finally:
        conn.close()


def db():
    conn = sqlite3.connect(DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA wal_autocheckpoint = 256")
    return conn


def q_all(sql, params=None):
    conn = db()
    try:
        cur = conn.cursor()
        cur.execute(sql, params or [])
        cols = [c[0] for c in cur.description]
        rows = []
        for r in cur.fetchall():
            row = {}
            for k, v in zip(cols, r):
                if k in MONEY_FIELDS and isinstance(v, (int, float)):
                    row[k] = round(v / 100, 2)
                else:
                    row[k] = conv(v)
            rows.append(row)
        return rows
    finally:
        conn.close()


def q_one(sql, params=None):
    rows = q_all(sql, params)
    return rows[0] if rows else None


@contextmanager
def tx():
    """写事务：BEGIN IMMEDIATE 先取写锁，SQLite 单写者下避免校验后互踩。"""
    conn = db()
    conn.isolation_level = None
    cur = conn.cursor()
    try:
        cur.execute("BEGIN IMMEDIATE")
        yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


DB_LOCK = acquire_db_lock()
ensure_schema()


def page_args():
    page = integer(request.args.get("page", 1), "页码", min_value=1)
    size = integer(request.args.get("page_size", 50), "每页条数", min_value=1)
    if size > 100:
        raise ApiError("每页条数不能超过100")
    return page, size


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


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; connect-src 'self'; font-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    )
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    if request.is_secure:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


@app.errorhandler(ApiError)
def on_api_error(e):
    return jsonify({"status": "error", "message": e.message}), e.code


@app.errorhandler(sqlite3.IntegrityError)
def on_integrity_error(e):
    app.logger.warning("数据库约束校验失败：%s", e)
    return jsonify({"status": "error", "message": "数据校验失败，库存或金额不满足约束，请刷新后重试"}), 400


@app.errorhandler(sqlite3.OperationalError)
def on_operational_error(e):
    app.logger.warning("数据库繁忙或不可用：%s", e)
    resp = jsonify({"status": "error", "message": "数据库繁忙或不可用，请稍后重试"})
    resp.status_code = 503
    resp.headers["Retry-After"] = "3"
    return resp


@app.errorhandler(Exception)
def on_error(e):
    if isinstance(e, HTTPException):
        return jsonify({"status": "error", "message": e.description}), e.code
    app.logger.exception(e)
    return jsonify({"status": "error", "message": "服务器内部错误，请稍后重试"}), 500


# ---------- 登录与基础数据 ----------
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


@app.route("/api/login", methods=["POST"])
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


@app.route("/api/logout", methods=["POST"])
@login_ok
def logout():
    token = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    with tx() as cur:
        cur.execute("DELETE FROM Sessions WHERE TokenHash = ?", (token_hash(token),))
    return jsonify({"status": "success"})


@app.route("/api/password", methods=["POST"])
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


@app.route("/api/categories", methods=["GET"])
@login_ok
def categories():
    rows = q_all("SELECT DISTINCT Category FROM Products WHERE Category IS NOT NULL AND Category <> '' ORDER BY Category")
    return jsonify([r["Category"] for r in rows])


@app.route("/api/stats/operator-stat", methods=["GET"])
@login_ok
def operator_stats():
    start = request.args.get("start") or "2000-01-01"
    end = request.args.get("end") or "2099-12-31"
    to_date(start, "开始日期")
    to_date(end, "结束日期")
    rows = q_all(
        """
        SELECT u.Username,
               IFNULL(s.SaleCount, 0) AS SaleCount,
               IFNULL(s.SaleTotal, 0) AS SaleTotal,
               IFNULL(r.RefundCount, 0) AS RefundCount,
               IFNULL(r.RefundTotal, 0) AS RefundTotal
        FROM Users u
        LEFT JOIN (
            SELECT Operator, COUNT(SaleID) AS SaleCount, SUM(TotalAmount) AS SaleTotal
            FROM SalesOrders WHERE SaleTime BETWEEN ? AND ? GROUP BY Operator
        ) s ON u.Username = s.Operator
        LEFT JOIN (
            SELECT Operator, COUNT(RefundID) AS RefundCount, SUM(RefundAmount) AS RefundTotal
            FROM Refunds WHERE RefundTime BETWEEN ? AND ? GROUP BY Operator
        ) r ON u.Username = r.Operator
        """,
        [start, f"{end} 23:59:59", start, f"{end} 23:59:59"],
    )
    return jsonify(rows)


@app.route("/api/export/preview-sales", methods=["GET"])
@login_ok
def export_rows():
    start = request.args.get("start") or None
    end = request.args.get("end") or None
    if not start and not end:
        end = date.today().strftime("%Y-%m-%d")
        start = (date.today() - timedelta(days=6)).strftime("%Y-%m-%d")
    if start:
        to_date(start, "开始日期")
    if end:
        to_date(end, "结束日期")
    if start and end and start > end:
        raise ApiError("开始日期不能晚于结束日期")
    where = " WHERE 1=1"
    params = []
    if start:
        where += " AND so.SaleTime >= ?"
        params.append(start)
    if end:
        where += " AND so.SaleTime <= ?"
        params.append(f"{end} 23:59:59")
    count = q_one(
        "SELECT COUNT(*) AS C FROM SalesOrders so JOIN SaleItems si ON so.SaleID = si.SaleID" + where,
        params,
    )["C"]
    if int(count) > 30000:
        raise ApiError(f"当前日期范围共有 {int(count)} 条明细，超过单次导出上限 30000 条，请缩小日期范围分批导出")
    rows = q_all(
        """
        SELECT so.SaleID, so.TotalAmount, so.PayMethod, so.CustomerCount,
               so.SaleTime, so.Operator, p.ProductName, si.Quantity, si.UnitPrice, si.SubTotal
        FROM SalesOrders so
        JOIN SaleItems si ON so.SaleID = si.SaleID
        JOIN Products p ON si.ProductID = p.ProductID
        """
        + where + " ORDER BY so.SaleTime DESC, so.SaleID DESC, si.ItemID DESC",
        params,
    )
    return jsonify(rows)


# ---------- 商品与批次 ----------
@app.route("/api/products", methods=["GET"])
@login_ok
def products():
    return jsonify(q_all("SELECT * FROM Products ORDER BY ProductID"))


@app.route("/api/products", methods=["POST"])
@admin_ok
def add_product():
    data = body()
    name = text(data.get("ProductName"), "商品名称", 50)
    category = text(data.get("Category"), "分类", 30, required=False) or "未分类"
    cost = money(data.get("PurchasePrice"), "进货单价")
    price = money(data.get("SalePrice"), "销售单价")
    cost_cents = money_cents(data.get("PurchasePrice"), "进货单价")
    price_cents = money_cents(data.get("SalePrice"), "销售单价")
    stock = integer(data.get("Stock", 0), "库存", min_value=0)
    unit = text(data.get("Unit"), "单位", 10, required=False) or "件"
    with tx() as cur:
        cur.execute(
            """
            INSERT INTO Products (ProductName, Category, PurchasePrice, SalePrice, Stock, InitialStock, Unit)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (name, category, cost_cents, price_cents, stock, unit),
        )
        pid = cur.lastrowid
        if stock:
            # 初始库存通过「期初建账」调整流水记录，保证库存变动有据可查
            cur.execute(
                "INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator) VALUES (?, ?, ?, ?)",
                (pid, stock, "期初建账", g.user["username"]),
            )
    return jsonify({
        "status": "success",
        "message": "商品新增成功",
        "product": {
            "ProductID": pid, "ProductName": name, "Category": category,
            "PurchasePrice": cost, "SalePrice": price,
            "Stock": stock, "InitialStock": 0, "Unit": unit,
        },
    })


@app.route("/api/products/<int:pid>", methods=["PUT"])
@admin_ok
def edit_product(pid):
    data = body()
    name = text(data.get("ProductName"), "商品名称", 50)
    category = text(data.get("Category"), "分类", 30, required=False) or "未分类"
    cost_cents = money_cents(data.get("PurchasePrice"), "进货单价")
    price_cents = money_cents(data.get("SalePrice"), "销售单价")
    unit = text(data.get("Unit"), "单位", 10, required=False) or "件"
    with tx() as cur:
        cur.execute("SELECT ProductID FROM Products WHERE ProductID = ?", [pid])
        if not cur.fetchone():
            raise ApiError("商品不存在", 404)
        cur.execute(
            """
            UPDATE Products
               SET ProductName = ?, Category = ?, PurchasePrice = ?, SalePrice = ?, Unit = ?
             WHERE ProductID = ?
            """,
            (name, category, cost_cents, price_cents, unit, pid),
        )
    return jsonify({
        "status": "success",
        "message": "商品信息已更新",
        "product": {
            "ProductID": pid, "ProductName": name, "Category": category,
            "PurchasePrice": money(data.get("PurchasePrice"), "进货单价"),
            "SalePrice": money(data.get("SalePrice"), "销售单价"),
            "Unit": unit,
        },
    })


@app.route("/api/products/<int:pid>", methods=["DELETE"])
@admin_ok
def delete_product(pid):
    with tx() as cur:
        cur.execute(
            """
            SELECT p.Stock,
                   (SELECT COUNT(*) FROM PurchaseItems WHERE ProductID = p.ProductID)
                 + (SELECT COUNT(*) FROM SaleItems WHERE ProductID = p.ProductID)
                 + (SELECT COUNT(*) FROM Refunds WHERE ProductID = p.ProductID) AS n
            FROM Products p WHERE p.ProductID = ?
            """,
            [pid],
        )
        used = cur.fetchone()
        if not used:
            raise ApiError("商品不存在", 404)
        if used["n"] > 0:
            raise ApiError("该商品已有进货/销售/退款记录，不允许删除，可将库存调整为0")
        if used["Stock"] != 0:
            raise ApiError(f"该商品当前库存为 {used['Stock']}，请先调整为0再删除")
        # 仅剩库存调整流水时允许删除，用于纠正建档错误
        cur.execute("DELETE FROM StockAdjustments WHERE ProductID = ?", [pid])
        cur.execute("DELETE FROM Products WHERE ProductID = ?", [pid])
    return jsonify({"status": "success", "message": "商品已删除"})


@app.route("/api/products/<int:pid>/batches", methods=["GET"])
@login_ok
def batches(pid):
    product = q_one(
        "SELECT ProductID, ProductName, Category, Unit, Stock, PurchasePrice, SalePrice FROM Products WHERE ProductID = ?",
        [pid],
    )
    if not product:
        raise ApiError("商品不存在", 404)
    rows = q_all(
        """
        SELECT ROW_NUMBER() OVER (ORDER BY po.OrderTime ASC, pi.ItemID ASC) AS BatchNo,
               pi.ItemID, pi.OrderID, po.Supplier, po.OrderTime, po.Operator,
               pi.Quantity, pi.UnitPrice, pi.ProduceDate, pi.ShelfLifeDays, pi.ExpireDate
        FROM PurchaseItems pi
        JOIN PurchaseOrders po ON po.OrderID = pi.OrderID
        WHERE pi.ProductID = ?
        ORDER BY po.OrderTime DESC, pi.ItemID DESC
        """,
        [pid],
    )
    today = date.today()
    for b in rows:
        if not b.get("ExpireDate"):
            b["DaysToExpire"] = None
            b["Status"] = "unknown"
            continue
        d = (datetime.strptime(str(b["ExpireDate"])[:10], "%Y-%m-%d").date() - today).days
        b["DaysToExpire"] = d
        b["Status"] = "expired" if d < 0 else ("expiring" if d <= 7 else "normal")
    latest = rows[0] if rows else None
    return jsonify({
        "product": product,
        "summary": {
            "batch_count": len(rows),
            "total_purchase_qty": sum(int(b["Quantity"] or 0) for b in rows),
            "total_purchase_amount": round(sum(float(b["UnitPrice"] or 0) * float(b["Quantity"] or 0) for b in rows), 2),
            "latest_order_time": latest["OrderTime"] if latest else None,
            "latest_batch_no": latest["BatchNo"] if latest else None,
            "latest_batch_expire": latest["ExpireDate"] if latest else None,
            "expired_count": sum(1 for b in rows if b["Status"] == "expired"),
            "expiring_count": sum(1 for b in rows if b["Status"] == "expiring"),
        },
        "batches": rows,
    })


# ---------- 进货 ----------
@app.route("/api/purchase", methods=["POST"])
@admin_ok
def add_purchase():
    data = body()
    supplier = text(data.get("Supplier"), "供应商", 50)
    operator = g.user["username"]
    items = data.get("Items")
    if not isinstance(items, list) or not items:
        raise ApiError("进货明细不能为空")
    cleaned = []
    lines = []
    total_cents = 0
    for i, item in enumerate(items, 1):
        pid = integer(item.get("ProductID"), f"第{i}行商品ID")
        qty = integer(item.get("Quantity"), f"第{i}行进货数量", min_value=1)
        price = money(item.get("UnitPrice"), f"第{i}行进货单价")
        price_cents = money_cents(item.get("UnitPrice"), f"第{i}行进货单价")
        pdate = to_date(item.get("ProduceDate"), f"第{i}行生产日期")
        shelf_raw = item.get("ShelfLifeDays")
        shelf = None if shelf_raw in (None, "") else integer(shelf_raw, f"第{i}行保质期天数", min_value=0)
        p = q_one("SELECT ProductName FROM Products WHERE ProductID = ?", [pid])
        if not p:
            raise ApiError(f"第{i}行商品不存在（ID={pid}）")
        if pdate and pdate > date.today():
            raise ApiError(f"第{i}行生产日期不能晚于今天")
        sub_cents = qty * price_cents
        total_cents += sub_cents
        produce_text = pdate.strftime("%Y-%m-%d") if pdate else None
        cleaned.append({
            "ProductID": pid, "ProductName": p["ProductName"], "Quantity": qty,
            "UnitPrice": price, "SubTotal": round(sub_cents / 100, 2),
            "ProduceDate": produce_text, "ShelfLifeDays": shelf,
        })
        lines.append((pid, qty, price_cents, produce_text, shelf))
    with tx() as cur:
        cur.execute(
            "INSERT INTO PurchaseOrders (Supplier, TotalAmount, Operator) VALUES (?, ?, ?)",
            (supplier, total_cents, operator),
        )
        oid = cur.lastrowid
        for pid, qty, price_cents, produce_text, shelf in lines:
            cur.execute(
                "INSERT INTO PurchaseItems (OrderID, ProductID, Quantity, UnitPrice, ProduceDate, ShelfLifeDays) VALUES (?, ?, ?, ?, ?, ?)",
                (oid, pid, qty, price_cents, produce_text, shelf),
            )
            cur.execute(
                "UPDATE Products SET Stock = Stock + ?, PurchasePrice = ? WHERE ProductID = ?",
                (qty, price_cents, pid),
            )
    return jsonify({
        "status": "success",
        "message": "进货单创建成功",
        "report": {
            "OrderID": oid, "Supplier": supplier, "Operator": operator,
            "TotalAmount": round(total_cents / 100, 2), "Items": cleaned,
            "OrderTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    })


@app.route("/api/purchase", methods=["GET"])
@login_ok
def purchase_list():
    base = """
        SELECT po.OrderID, po.Supplier, po.TotalAmount, po.OrderTime, po.Operator,
               pi.ItemID, pi.ProductID, p.ProductName, pi.Quantity, pi.UnitPrice,
               pi.ProduceDate, pi.ShelfLifeDays, pi.ExpireDate
        FROM PurchaseOrders po
        JOIN PurchaseItems pi ON po.OrderID = pi.OrderID
        JOIN Products p ON pi.ProductID = p.ProductID
    """
    kw = (request.args.get("q") or "").strip()
    where, args = "", []
    if kw:
        like = f"%{kw}%"
        where = (" WHERE (p.ProductName LIKE ? OR po.Supplier LIKE ? OR CAST(po.OrderID AS TEXT) LIKE ?"
                 " OR p.Pinyin LIKE ? OR p.PinyinInitials LIKE ?)")
        args = [like] * 5
    page, size = page_args()
    stat = q_one(
        """
        SELECT COUNT(*) AS n, COUNT(DISTINCT po.OrderID) AS orders,
               IFNULL(SUM(pi.Quantity * pi.UnitPrice), 0) AS amount
        FROM PurchaseOrders po JOIN PurchaseItems pi ON po.OrderID = pi.OrderID
        JOIN Products p ON pi.ProductID = p.ProductID
        """ + where,
        args,
    )
    total = int(stat["n"])
    pages = max(1, (total + size - 1) // size)
    page = min(page, pages)
    rows = q_all(
        base + where + " ORDER BY po.OrderTime DESC, po.OrderID DESC, pi.ItemID ASC LIMIT ? OFFSET ?",
        args + [size, (page - 1) * size],
    )
    return jsonify({
        "items": rows, "page": page, "page_size": size, "total": total, "total_pages": pages,
        "order_count": int(stat["orders"]), "total_amount": round(float(stat["amount"] or 0) / 100, 2),
    })


# ---------- 收银与销售账单 ----------
@app.route("/api/sale", methods=["POST"])
@login_ok
def add_sale():
    data = body()
    pay = text(data.get("PayMethod"), "支付方式", 20, required=False) or "现金"
    if pay not in PAY_TYPES:
        raise ApiError(f"支付方式必须为：{'/'.join(PAY_TYPES)}")
    customers = integer(data.get("CustomerCount", 1), "客流人数", min_value=1)
    operator = g.user["username"]
    items = data.get("Items")
    if not isinstance(items, list) or not items:
        raise ApiError("购物车为空，无法结算")
    # 合并重复商品，再按数据库当前售价和库存重算
    wanted = {}
    for i, item in enumerate(items, 1):
        pid = integer(item.get("ProductID"), f"第{i}行商品ID")
        qty = integer(item.get("Quantity"), f"第{i}行数量", min_value=1)
        wanted[pid] = wanted.get(pid, 0) + qty
    cleaned = []
    lines = []
    with tx() as cur:
        # 校验和扣减放在同一个 IMMEDIATE 事务内，避免并发收银把库存扣成负数
        total_cents = 0
        for pid, qty in wanted.items():
            cur.execute(
                "SELECT ProductName, SalePrice AS SalePriceCents, Stock FROM Products WHERE ProductID = ?",
                [pid],
            )
            p = cur.fetchone()
            if not p:
                raise ApiError(f"商品不存在（ID={pid}）")
            if qty > p["Stock"]:
                raise ApiError(f"商品「{p['ProductName']}」库存不足：剩余 {p['Stock']}，需 {qty}")
            price_cents = int(p["SalePriceCents"])
            sub_cents = qty * price_cents
            total_cents += sub_cents
            cleaned.append({
                "ProductID": pid, "ProductName": p["ProductName"], "Quantity": qty,
                "UnitPrice": round(price_cents / 100, 2),
                "SubTotal": round(sub_cents / 100, 2),
            })
            lines.append((pid, p["ProductName"], qty, price_cents, sub_cents))
        cur.execute(
            "INSERT INTO SalesOrders (TotalAmount, PayMethod, CustomerCount, Operator) VALUES (?, ?, ?, ?)",
            (total_cents, pay, customers, operator),
        )
        sid = cur.lastrowid
        for pid, name, qty, price_cents, sub_cents in lines:
            cur.execute(
                "INSERT INTO SaleItems (SaleID, ProductID, Quantity, UnitPrice, SubTotal) VALUES (?, ?, ?, ?, ?)",
                (sid, pid, qty, price_cents, sub_cents),
            )
            cur.execute(
                "UPDATE Products SET Stock = Stock - ? WHERE ProductID = ? AND Stock >= ?",
                (qty, pid, qty),
            )
            if cur.rowcount != 1:
                raise ApiError(f"商品「{name}」库存不足，请刷新后重试")
    return jsonify({
        "status": "success",
        "message": "收款成功",
        "report": {
            "SaleID": sid, "PayMethod": pay, "CustomerCount": customers, "Operator": operator,
            "TotalAmount": round(total_cents / 100, 2), "Items": cleaned,
            "SaleTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    })


@app.route("/api/sales", methods=["GET"])
@login_ok
def sales_list():
    start = request.args.get("start") or None
    end = request.args.get("end") or None
    if start:
        to_date(start, "开始日期")
    if end:
        to_date(end, "结束日期")
        end = f"{end} 23:59:59"
    where = " WHERE 1=1"
    params = []
    if start:
        where += " AND so.SaleTime >= ?"
        params.append(start)
    if end:
        where += " AND so.SaleTime <= ?"
        params.append(end)
    base = """
        SELECT so.SaleID, so.TotalAmount, so.PayMethod, so.CustomerCount,
               so.SaleTime, so.Operator, si.ItemID, si.ProductID, p.ProductName,
               si.Quantity, si.UnitPrice, si.SubTotal
        FROM SalesOrders so
        JOIN SaleItems si ON so.SaleID = si.SaleID
        JOIN Products p ON si.ProductID = p.ProductID
    """
    page, size = page_args()
    stat = q_one(
        """
        SELECT COUNT(*) AS n, COUNT(DISTINCT so.SaleID) AS orders,
               IFNULL(SUM(si.SubTotal), 0) AS amount
        FROM SalesOrders so
        JOIN SaleItems si ON so.SaleID = si.SaleID
        JOIN Products p ON si.ProductID = p.ProductID
        """ + where,
        params,
    )
    total = int(stat["n"])
    pages = max(1, (total + size - 1) // size)
    page = min(page, pages)
    rows = q_all(
        base + where + " ORDER BY so.SaleTime DESC, so.SaleID DESC, si.ItemID DESC LIMIT ? OFFSET ?",
        params + [size, (page - 1) * size],
    )
    return jsonify({
        "items": rows, "page": page, "page_size": size, "total": total, "total_pages": pages,
        "order_count": int(stat["orders"]), "total_amount": round(float(stat["amount"] or 0) / 100, 2),
    })


@app.route("/api/sales/orders", methods=["GET"])
@login_ok
def recent_orders():
    limit = min(integer(request.args.get("limit", 100), "返回条数", min_value=1), 300)
    return jsonify(q_all(
        """
        SELECT SaleID, TotalAmount, PayMethod, CustomerCount, SaleTime, Operator
        FROM SalesOrders ORDER BY SaleTime DESC, SaleID DESC LIMIT ?
        """,
        [limit],
    ))


@app.route("/api/sales/<int:sid>/items", methods=["GET"])
@login_ok
def sale_items(sid):
    order = q_one("SELECT SaleID, TotalAmount, PayMethod, SaleTime FROM SalesOrders WHERE SaleID = ?", [sid])
    if not order:
        raise ApiError("销售单不存在", 404)
    items = q_all(
        """
        SELECT si.ProductID, p.ProductName, si.Quantity, si.UnitPrice, si.SubTotal,
               IFNULL(r.RefundedQty, 0) AS RefundedQty
        FROM SaleItems si
        JOIN Products p ON si.ProductID = p.ProductID
        LEFT JOIN (
            SELECT SaleID, ProductID, SUM(Quantity) AS RefundedQty FROM Refunds GROUP BY SaleID, ProductID
        ) r ON si.SaleID = r.SaleID AND si.ProductID = r.ProductID
        WHERE si.SaleID = ?
        """,
        [sid],
    )
    return jsonify({"order": order, "items": items})


# ---------- 退款 ----------
@app.route("/api/refund-reasons", methods=["GET"])
@login_ok
def refund_reasons():
    return jsonify({"groups": REASONS, "custom_category": OTHER_CAT})


@app.route("/api/refund", methods=["POST"])
@admin_ok
def add_refund():
    data = body()
    sid = integer(data.get("SaleID"), "原销售单号")
    pid = integer(data.get("ProductID"), "商品ID")
    qty = integer(data.get("Quantity"), "退款数量", min_value=1)
    tag = text(data.get("ReasonTag"), "退款原因标签", 20, required=False)
    note = text(data.get("ReasonNote") or data.get("Reason"), "退款原因备注", 100, required=False)
    operator = g.user["username"]
    if tag:
        if tag not in TAG_INFO:
            raise ApiError("退款原因标签不在预设分类中，请重新选择")
        reason, category, restock = tag, TAG_INFO[tag]["category"], TAG_INFO[tag]["restock"]
    else:
        if not note:
            raise ApiError("请选择退款原因标签；如无对应情况，请手动填写退款备注")
        reason, category = note, OTHER_CAT
        restock = flag(data["Restock"], "退回商品是否可上架") if data.get("Restock") is not None else True
    with tx() as cur:
        # 可退数量校验与退款记账在同一事务内，避免并发重复退款
        cur.execute(
            """
            SELECT si.Quantity AS SoldQty, si.UnitPrice AS UnitPriceCents, p.ProductName,
                   IFNULL(r.RefundedQty, 0) AS RefundedQty
            FROM SaleItems si
            JOIN Products p ON si.ProductID = p.ProductID
            LEFT JOIN (
                SELECT SaleID, ProductID, SUM(Quantity) AS RefundedQty FROM Refunds GROUP BY SaleID, ProductID
            ) r ON si.SaleID = r.SaleID AND si.ProductID = r.ProductID
            WHERE si.SaleID = ? AND si.ProductID = ?
            """,
            [sid, pid],
        )
        item = cur.fetchone()
        if not item:
            raise ApiError("原销售单中不存在该商品，无法退款")
        left = item["SoldQty"] - item["RefundedQty"]
        if qty > left:
            raise ApiError(f"退款数量超出可退数量，该商品剩余可退 {left} 件")
        price_cents = int(item["UnitPriceCents"])
        amount_cents = qty * price_cents
        cur.execute(
            """
            INSERT INTO Refunds (SaleID, ProductID, Quantity, RefundAmount, Reason, ReasonCategory, Restock, Operator)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (sid, pid, qty, amount_cents, reason, category, 1 if restock else 0, operator),
        )
        rid = cur.lastrowid
        aid = None
        if restock:
            cur.execute("UPDATE Products SET Stock = Stock + ? WHERE ProductID = ?", (qty, pid))
        else:
            # 不可上架：退款 +N 同时报损 -N，库存净不变
            cur.execute(
                "INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator) VALUES (?, ?, ?, ?)",
                (pid, -qty, f"退货下架报损（退款 #{rid}）", operator),
            )
            aid = cur.lastrowid
    return jsonify({
        "status": "success",
        "message": "退款办理成功",
        "report": {
            "RefundID": rid, "SaleID": sid, "ProductName": item["ProductName"],
            "Quantity": qty, "UnitPrice": round(price_cents / 100, 2),
            "RefundAmount": round(amount_cents / 100, 2),
            "Reason": reason, "ReasonCategory": category, "Restock": bool(restock),
            "StockChange": qty if restock else 0, "AdjustID": aid, "Operator": operator,
            "RefundTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    })


@app.route("/api/refunds", methods=["GET"])
@login_ok
def refund_list():
    base = "SELECT r.*, p.ProductName FROM Refunds r JOIN Products p ON r.ProductID = p.ProductID"
    kw = (request.args.get("q") or "").strip()
    where, args = "", []
    if kw:
        like = f"%{kw}%"
        where = (" WHERE (p.ProductName LIKE ? OR r.Reason LIKE ? OR r.ReasonCategory LIKE ?"
                 " OR CAST(r.SaleID AS TEXT) LIKE ? OR CAST(r.RefundID AS TEXT) LIKE ?"
                 " OR r.Operator LIKE ? OR p.Pinyin LIKE ? OR p.PinyinInitials LIKE ?)")
        args = [like] * 8
    page, size = page_args()
    stat = q_one(
        """
        SELECT COUNT(*) AS n, IFNULL(SUM(r.RefundAmount), 0) AS amount,
               IFNULL(SUM(CASE WHEN r.Restock = 1 THEN 1 ELSE 0 END), 0) AS restocked,
               IFNULL(SUM(CASE WHEN r.Restock = 0 THEN 1 ELSE 0 END), 0) AS written
        FROM Refunds r JOIN Products p ON r.ProductID = p.ProductID
        """ + where,
        args,
    )
    total = int(stat["n"])
    pages = max(1, (total + size - 1) // size)
    page = min(page, pages)
    rows = q_all(
        base + where + " ORDER BY r.RefundTime DESC, r.RefundID DESC LIMIT ? OFFSET ?",
        args + [size, (page - 1) * size],
    )
    return jsonify({
        "items": rows, "page": page, "page_size": size, "total": total, "total_pages": pages,
        "total_amount": round(float(stat["amount"] or 0) / 100, 2),
        "restock_count": int(stat["restocked"] or 0), "writeoff_count": int(stat["written"] or 0),
    })


# ---------- 库存调整 ----------
@app.route("/api/stock-adjust", methods=["POST"])
@admin_ok
def adjust():
    data = body()
    pid = integer(data.get("ProductID"), "商品ID")
    qty = integer(data.get("Quantity"), "调整数量", min_value=None)
    if qty == 0:
        raise ApiError("调整数量不能为 0（盘盈填正数，报损/盘亏填负数）")
    reason = text(data.get("Reason"), "调整原因", 100)
    operator = g.user["username"]
    with tx() as cur:
        cur.execute("SELECT ProductName, Stock FROM Products WHERE ProductID = ?", [pid])
        p = cur.fetchone()
        if not p:
            raise ApiError("商品不存在", 404)
        before = int(p["Stock"])
        after = before + qty
        if after < 0:
            raise ApiError(f"调整后库存不能为负数：当前库存 {before}，调整数量 {qty}")
        cur.execute(
            "INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator) VALUES (?, ?, ?, ?)",
            (pid, qty, reason, operator),
        )
        aid = cur.lastrowid
        cur.execute(
            "UPDATE Products SET Stock = Stock + ? WHERE ProductID = ? AND Stock + ? >= 0",
            (qty, pid, qty),
        )
        if cur.rowcount != 1:
            raise ApiError("库存已变化，请刷新后重试")
    return jsonify({
        "status": "success",
        "message": "库存调整成功",
        "report": {
            "AdjustID": aid, "ProductID": pid, "ProductName": p["ProductName"],
            "Quantity": qty, "Reason": reason, "Operator": operator,
            "BeforeStock": before, "AfterStock": after,
            "AdjustTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    })


# ---------- 看板与货款审核 ----------
@app.route("/api/stats/purchase-vs-sale", methods=["GET"])
@login_ok
def audit_rows():
    return jsonify(q_all(
        """
        SELECT p.ProductID, p.ProductName, p.Pinyin, p.PinyinInitials,
               p.InitialStock, p.Stock AS CurrentStock,
               IFNULL(i.qty, 0) AS TotalPurchaseQty, IFNULL(i.cost, 0) AS TotalPurchaseCost,
               IFNULL(s.qty, 0) AS TotalSaleQty, IFNULL(s.amount, 0) AS TotalSaleRevenue,
               IFNULL(r.qty, 0) AS RefundQty, IFNULL(a.qty, 0) AS AdjustQty
        FROM Products p
        LEFT JOIN (
            SELECT ProductID, SUM(Quantity) AS qty, SUM(Quantity * UnitPrice) AS cost
            FROM PurchaseItems GROUP BY ProductID
        ) i ON p.ProductID = i.ProductID
        LEFT JOIN (
            SELECT si.ProductID, SUM(si.Quantity) AS qty, SUM(si.SubTotal) AS amount
            FROM SaleItems si JOIN SalesOrders so ON si.SaleID = so.SaleID GROUP BY si.ProductID
        ) s ON p.ProductID = s.ProductID
        LEFT JOIN (
            SELECT ProductID, SUM(Quantity) AS qty FROM Refunds GROUP BY ProductID
        ) r ON p.ProductID = r.ProductID
        LEFT JOIN (
            SELECT ProductID, SUM(Quantity) AS qty FROM StockAdjustments GROUP BY ProductID
        ) a ON p.ProductID = a.ProductID
        ORDER BY p.ProductID
        """
    ))


def day_stats(day):
    d0 = day.strftime("%Y-%m-%d")
    d1 = (day + timedelta(days=1)).strftime("%Y-%m-%d")
    sale = q_one(
        """
        SELECT IFNULL(SUM(TotalAmount), 0) AS sales, COUNT(*) AS orders,
               IFNULL(SUM(CustomerCount), 0) AS customers
        FROM SalesOrders WHERE SaleTime >= ? AND SaleTime < ?
        """,
        [d0, d1],
    )
    refund = q_one(
        "SELECT IFNULL(SUM(RefundAmount), 0) AS amount, COUNT(*) AS cnt FROM Refunds WHERE RefundTime >= ? AND RefundTime < ?",
        [d0, d1],
    )
    return {
        "sales": round(int(sale["sales"] or 0) / 100, 2),
        "orders": int(sale["orders"] or 0),
        "customers": int(sale["customers"] or 0),
        "refund_amount": round(int(refund["amount"] or 0) / 100, 2),
        "refund_count": int(refund["cnt"] or 0),
    }


def trend_days(today):
    start = today - timedelta(days=29)
    end = today + timedelta(days=1)
    rows = q_all(
        """
        SELECT date(SaleTime) AS d, SUM(TotalAmount) AS sales,
               COUNT(*) AS orders, SUM(CustomerCount) AS customers
        FROM SalesOrders WHERE SaleTime >= ? AND SaleTime < ?
        GROUP BY date(SaleTime)
        """,
        [start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")],
    )
    by_day = {str(r["d"])[:10]: r for r in rows}
    points = []
    for i in range(30):
        d = start + timedelta(days=i)
        key = d.strftime("%Y-%m-%d")
        r = by_day.get(key)
        points.append({
            "label": f"{d.strftime('%m-%d')} 周{'一二三四五六日'[d.weekday()]}",
            "date": key,
            "sales": round(int(r["sales"] or 0) / 100, 2) if r else 0.0,
            "orders": int(r["orders"]) if r else 0,
            "customers": int(r["customers"]) if r else 0,
        })
    return points


def trend_months(today):
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        months.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    months.reverse()
    start = date(months[0][0], months[0][1], 1).strftime("%Y-%m-%d")
    end = (today + timedelta(days=1)).strftime("%Y-%m-%d")
    rows = q_all(
        """
        SELECT CAST(strftime('%Y', SaleTime) AS INTEGER) AS y,
               CAST(strftime('%m', SaleTime) AS INTEGER) AS m,
               SUM(TotalAmount) AS sales,
               COUNT(*) AS orders, SUM(CustomerCount) AS customers
        FROM SalesOrders WHERE SaleTime >= ? AND SaleTime < ?
        GROUP BY strftime('%Y', SaleTime), strftime('%m', SaleTime)
        """,
        [start, end],
    )
    by_month = {(int(r["y"]), int(r["m"])): r for r in rows}
    points = []
    for yy, mm in months:
        r = by_month.get((yy, mm))
        points.append({
            "label": f"{yy}-{mm:02d}",
            "sales": round(int(r["sales"] or 0) / 100, 2) if r else 0.0,
            "orders": int(r["orders"]) if r else 0,
            "customers": int(r["customers"]) if r else 0,
        })
    return points


@app.route("/api/stats/dashboard", methods=["GET"])
@login_ok
def dashboard():
    today = date.today()
    year_start = today - timedelta(days=364)
    ys = year_start.strftime("%Y-%m-%d")
    ye = (today + timedelta(days=1)).strftime("%Y-%m-%d")
    year_sale = q_one(
        """
        SELECT IFNULL(SUM(TotalAmount), 0) AS sales, COUNT(*) AS orders,
               IFNULL(SUM(CustomerCount), 0) AS customers
        FROM SalesOrders WHERE SaleTime >= ? AND SaleTime < ?
        """,
        [ys, ye],
    )
    year_refund = q_one(
        "SELECT IFNULL(SUM(RefundAmount), 0) AS amount, COUNT(*) AS cnt FROM Refunds WHERE RefundTime >= ? AND RefundTime < ?",
        [ys, ye],
    )
    year_cost = q_one(
        """
        SELECT IFNULL(SUM(si.Quantity * p.PurchasePrice), 0) AS cost
        FROM SaleItems si
        JOIN SalesOrders so ON so.SaleID = si.SaleID
        JOIN Products p ON p.ProductID = si.ProductID
        WHERE so.SaleTime >= ? AND so.SaleTime < ?
        """,
        [ys, ye],
    )
    sales_cents = int(year_sale["sales"] or 0)
    refund_cents = int(year_refund["amount"] or 0)
    cost_cents = int(year_cost["cost"] or 0)
    recs = restock_data()
    low = q_all("SELECT ProductID, ProductName, Category, Stock, Unit, SalePrice FROM Products WHERE Stock <= 10 ORDER BY Stock ASC, ProductID ASC")
    expiring = sorted(
        [
            {
                "ProductID": r["ProductID"], "ProductName": r["ProductName"],
                "CurrentStock": r["CurrentStock"], "NearestExpireDate": r["NearestExpireDate"],
                "DaysToExpire": r["DaysToExpire"],
            }
            for r in recs
            if r["DaysToExpire"] is not None and r["DaysToExpire"] <= 7
        ],
        key=lambda x: x["DaysToExpire"],
    )
    return jsonify({
        "today": day_stats(today),
        "yesterday": day_stats(today - timedelta(days=1)),
        "year": {
            "start_date": ys, "end_date": today.strftime("%Y-%m-%d"),
            "sales": round(sales_cents / 100, 2),
            "net_income": round((sales_cents - refund_cents - cost_cents) / 100, 2),
            "orders": int(year_sale["orders"] or 0),
            "customers": int(year_sale["customers"] or 0),
            "refund_amount": round(refund_cents / 100, 2),
            "refund_count": int(year_refund["cnt"] or 0),
        },
        "trends": {"30d": trend_days(today), "12m": trend_months(today)},
        "low_stock": low,
        "expiring": expiring,
    })


# ---------- 进货推荐 ----------
def restock_data():
    # 近 7 天日均销量
    avg_rows = q_all(
        """
        SELECT si.ProductID, SUM(si.Quantity) / 7.0 AS avg_qty
        FROM SaleItems si
        JOIN SalesOrders so ON si.SaleID = so.SaleID
        WHERE so.SaleTime >= datetime('now', 'localtime', '-7 days')
        GROUP BY si.ProductID
        """
    )
    avg_map = {r["ProductID"]: float(r["avg_qty"] or 0) for r in avg_rows}
    max_avg = max(avg_map.values()) or 1.0
    rows = q_all(
        """
        SELECT p.ProductID, p.ProductName, p.Stock, p.PurchasePrice AS PurchasePriceCents,
               (
                   SELECT pi.ExpireDate
                   FROM PurchaseItems pi JOIN PurchaseOrders po ON po.OrderID = pi.OrderID
                   WHERE pi.ProductID = p.ProductID
                   ORDER BY po.OrderTime DESC, pi.ItemID DESC
                   LIMIT 1
               ) AS LastExpire
        FROM Products p
        ORDER BY p.ProductID
        """
    )
    # 按先进先出估算批次剩余量，拆分未过期库存与已过期库存
    fifo_rows = q_all(
        """
        WITH b AS (
            SELECT pi.ProductID, pi.Quantity, pi.ExpireDate,
                   SUM(pi.Quantity) OVER (
                       PARTITION BY pi.ProductID ORDER BY po.OrderTime, pi.ItemID
                       ROWS UNBOUNDED PRECEDING
                   ) AS cum
            FROM PurchaseItems pi
            JOIN PurchaseOrders po ON po.OrderID = pi.OrderID
        ), t AS (
            SELECT ProductID, SUM(Quantity) AS total FROM b GROUP BY ProductID
        ), r AS (
            SELECT b.ProductID, t.total, b.ExpireDate,
                   CASE WHEN b.cum - (t.total - p.Stock) <= 0 THEN 0
                        WHEN b.cum - (t.total - p.Stock) >= b.Quantity THEN b.Quantity
                        ELSE b.cum - (t.total - p.Stock) END AS left_qty
            FROM b
            JOIN t ON t.ProductID = b.ProductID
            JOIN Products p ON p.ProductID = b.ProductID
        )
        SELECT ProductID, MAX(total) AS total,
               SUM(CASE WHEN ExpireDate IS NOT NULL AND ExpireDate < date('now', 'localtime')
                        THEN left_qty ELSE 0 END) AS expired_left,
               SUM(CASE WHEN ExpireDate IS NULL OR ExpireDate >= date('now', 'localtime')
                        THEN left_qty ELSE 0 END) AS valid_left
        FROM r
        GROUP BY ProductID
        """
    )
    fifo_map = {
        r["ProductID"]: (int(r["expired_left"] or 0), int(r["valid_left"] or 0), int(r["total"] or 0))
        for r in fifo_rows
    }
    today = date.today()
    out = []
    for r in rows:
        pid = r["ProductID"]
        stock = int(r["Stock"])
        avg = avg_map.get(pid, 0.0)
        expired_left, valid_left, purchased = fifo_map.get(pid, (0, 0, 0))
        # 无批次记录的库存（期初或调整）视为有效
        valid = min(stock, valid_left + max(0, stock - purchased))
        expired = stock - valid
        suggest = int(avg * 15)
        qty = max(0, suggest - valid)
        # 效期缺口占 60%，热销程度占 40%
        if suggest > 0:
            exp_score = round(100 * max(0.0, 1 - valid / suggest), 1)
            hot_score = round(exp_score * avg / max_avg, 1)
        else:
            exp_score = hot_score = 0.0
        weight = round(exp_score * 0.6 + hot_score * 0.4, 1)
        priority = "效期优先" if exp_score >= 50 else ("热销优先" if hot_score >= 25 else "常规")
        expire = r["LastExpire"]
        days = None
        soon = False
        if expire:
            try:
                days = (datetime.strptime(str(expire)[:10], "%Y-%m-%d").date() - today).days
                soon = 0 <= days <= 7
            except ValueError:
                pass
        out.append({
            "ProductID": pid, "ProductName": r["ProductName"],
            "CurrentStock": stock, "ValidStock": valid, "ExpiredStock": expired,
            "AvgDailySale": round(avg, 2), "SuggestStock": suggest,
            "SuggestOrderQty": qty,
            "EstimatedCost": round(qty * int(r["PurchasePriceCents"] or 0) / 100, 2),
            "ExpScore": exp_score, "HotScore": hot_score, "Weight": weight,
            "Priority": priority,
            "NearestExpireDate": str(expire)[:10] if expire else None,
            "DaysToExpire": days, "IsExpiringSoon": soon,
        })
    out.sort(key=lambda x: (-x["Weight"], -x["SuggestOrderQty"], x["ProductID"]))
    return out


@app.route("/api/recommend/restock", methods=["GET"])
@login_ok
def recommend():
    return jsonify(restock_data())


@app.route("/api/health", methods=["GET"])
def health():
    try:
        row = q_one("SELECT MAX(SaleTime) AS latest_sale FROM SalesOrders")
        return jsonify({
            "status": "success", "message": "ok", "database": "connected",
            "latest_sale_time": row["latest_sale"] if row else None,
        })
    except Exception:
        return jsonify({"status": "error", "message": "数据库连接失败"}), 503


@app.route("/")
def index():
    return app.send_static_file("index.html")


if __name__ == "__main__":
    serve(
        app,
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        threads=int(os.environ.get("THREADS", "8")),
    )
