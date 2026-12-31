"""演示模式：启动时为空库补全数据，并增量补齐缺失日期。

仅在 DEMO_AUTO_DATA=1 时由应用调用；不删除数据库、不改已有单据和密码。
"""
import logging
import random
import sqlite3
import threading
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from datetime import time as dtime

from .config import DB_PATH, SCHEMA_VERSION

logger = logging.getLogger(__name__)

_REFRESH_LOCK = threading.Lock()
_START_LOCK = threading.Lock()
_DAILY_THREAD = None

PAY_TYPES = ("现金", "微信", "支付宝")
REASONS = ("质量问题", "商品破损", "临期退货", "买错商品", "少发漏发", "顾客反悔")


def _seed_module():
    import sql.seed as seed_mod

    return seed_mod


def _order_count(rng, day):
    weekday = 260 if (day - date(2023, 1, 1)).days % 7 in (0, 6) else 180
    if day.month in (1, 2):
        seasonal = 1.16
    elif day.month in (6, 7, 8):
        seasonal = 1.10
    elif day.month in (11, 12):
        seasonal = 1.08
    else:
        seasonal = 1.00
    jitter = 1 + (rng.randint(0, 20) - 10) / 100
    return int(weekday * seasonal * jitter)


def _refund_meta(idx):
    if idx <= 2:
        return REASONS[idx], "质量问题", 0
    if idx == 4:
        return REASONS[idx], "超市差错", 1
    return REASONS[idx], "顾客原因", 1


def append_missing_days(conn, today=None):
    """在已有业务数据的库上，补齐最新销售日期到 today 之间的缺失日期。"""
    seed_mod = _seed_module()
    today = today or date.today()
    latest = conn.execute("SELECT MAX(SaleTime) FROM SalesOrders").fetchone()[0]
    if latest:
        last_date = date.fromisoformat(str(latest)[:10])
    else:
        last_date = today - timedelta(days=1)
    if last_date >= today:
        return 0

    days = [last_date + timedelta(days=i) for i in range(1, (today - last_date).days + 1)]
    conn.isolation_level = None
    conn.execute("BEGIN IMMEDIATE")
    try:
        created = 0
        for day in days:
            created += _append_day(conn, day, today, seed_mod)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return created


def _append_day(conn, day, today, seed_mod):
    now = datetime.now()
    rng = random.Random(f"demo-refresh-{day.isoformat()}")

    products = {}
    for row in conn.execute(
        "SELECT ProductID, ProductName, Category, PurchasePrice, SalePrice, Stock FROM Products"
    ):
        products[row["ProductID"]] = {
            "ProductID": row["ProductID"],
            "Category": row["Category"],
            "PurchasePrice": int(row["PurchasePrice"]),
            "SalePrice": int(row["SalePrice"]),
            "Stock": int(row["Stock"]),
        }
    if not products:
        return 0

    ticket = []
    for pid in products:
        weight = seed_mod.META.get(pid, (30, 50))[1]
        ticket.extend([pid] * max(1, int(weight)))

    count = _order_count(rng, day)
    if day == date.today():
        elapsed = (now - datetime.combine(day, dtime(8, 0))).total_seconds()
        span = max(600, int(elapsed))
    else:
        span = 50400

    orders = []
    demand = defaultdict(int)
    for _ in range(count):
        sale_time = datetime.combine(day, dtime(8, 0)) + timedelta(seconds=rng.randrange(span))
        r = rng.randrange(100)
        pay = PAY_TYPES[0] if r < 30 else PAY_TYPES[1] if r < 74 else PAY_TYPES[2]
        rc = rng.randrange(100)
        customers = 1 if rc < 46 else 2 if rc < 78 else 3 if rc < 93 else 4
        operator = "cashier" if rng.randrange(100) < 95 else "admin"
        rs = rng.randrange(100)
        slots = 1 if rs < 6 else 2 if rs < 34 else 3 if rs < 66 else 4 if rs < 88 else 5
        counts = defaultdict(int)
        for _ in range(slots):
            pid = ticket[rng.randrange(len(ticket))]
            rq = rng.randrange(100)
            qty = 1 if rq < 74 else 2 if rq < 94 else 3
            counts[pid] += qty
        for pid, qty in counts.items():
            demand[pid] += qty
        orders.append((sale_time, pay, customers, operator, dict(counts)))
    orders.sort(key=lambda item: item[0])

    # 缺货商品先补货，保证库存足够且账实勾稽成立
    supplier_by_cat = {row[0]: row[1] for row in seed_mod.SUPPLIERS}
    purchases = defaultdict(list)
    for pid, needed in demand.items():
        stock = products[pid]["Stock"]
        if needed <= stock:
            continue
        extra = needed - stock + 1 + pid % 5
        supplier = supplier_by_cat.get(products[pid]["Category"]) or "综合供应商"
        shelf = seed_mod.META.get(pid, (30, 0))[0]
        purchases[supplier].append((pid, extra, products[pid]["PurchasePrice"], shelf))
        products[pid]["Stock"] += extra

    for supplier, lines in purchases.items():
        total = sum(qty * price for _pid, qty, price, _shelf in lines)
        operator = "cashier" if rng.randrange(4) == 0 else "admin"
        order_time = datetime.combine(day, dtime(7, 0)) + timedelta(minutes=30 + rng.randrange(90))
        cur = conn.execute(
            "INSERT INTO PurchaseOrders (Supplier, TotalAmount, Operator, OrderTime) VALUES (?, ?, ?, ?)",
            (supplier, total, operator, order_time.strftime("%Y-%m-%d %H:%M:%S")),
        )
        order_id = cur.lastrowid
        produce_date = (day - timedelta(days=1)).strftime("%Y-%m-%d")
        for pid, qty, price, shelf in lines:
            conn.execute(
                "INSERT INTO PurchaseItems (OrderID, ProductID, Quantity, UnitPrice, ProduceDate, ShelfLifeDays) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (order_id, pid, qty, price, produce_date, shelf),
            )

    sold_items = []
    for sale_time, pay, customers, operator, counts in orders:
        total = sum(qty * products[pid]["SalePrice"] for pid, qty in counts.items())
        cur = conn.execute(
            "INSERT INTO SalesOrders (TotalAmount, PayMethod, CustomerCount, SaleTime, Operator) "
            "VALUES (?, ?, ?, ?, ?)",
            (total, pay, customers, sale_time.strftime("%Y-%m-%d %H:%M:%S"), operator),
        )
        sale_id = cur.lastrowid
        for pid, qty in counts.items():
            price = products[pid]["SalePrice"]
            sub = qty * price
            conn.execute(
                "INSERT INTO SaleItems (SaleID, ProductID, Quantity, UnitPrice, SubTotal) VALUES (?, ?, ?, ?, ?)",
                (sale_id, pid, qty, price, sub),
            )
            products[pid]["Stock"] -= qty
            sold_items.append((sale_id, pid, price, sale_time, operator))

    for sale_id, pid, price, sale_time, operator in sold_items:
        if rng.randrange(100) != 0:
            continue
        reason, category, restock = _refund_meta(rng.randrange(6))
        refund_time = sale_time + timedelta(hours=2 + rng.randrange(46))
        if refund_time > now:
            refund_time = now
        if refund_time < sale_time:
            continue
        refund_operator = "admin" if rng.randrange(10) == 2 else "cashier"
        cur = conn.execute(
            "INSERT INTO Refunds (SaleID, ProductID, Quantity, RefundAmount, Reason, ReasonCategory, "
            "Restock, RefundTime, Operator) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                sale_id, pid, 1, price, reason, category, restock,
                refund_time.strftime("%Y-%m-%d %H:%M:%S"), refund_operator,
            ),
        )
        refund_id = cur.lastrowid
        if restock:
            products[pid]["Stock"] += 1
        else:
            adjust_time = min(refund_time + timedelta(minutes=5), now)
            conn.execute(
                "INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator, AdjustTime) "
                "VALUES (?, ?, ?, ?, ?)",
                (pid, -1, f"退货下架报损（退款 #{refund_id}）", refund_operator,
                 adjust_time.strftime("%Y-%m-%d %H:%M:%S")),
            )

    # 每天 0-2 笔常规盘点/报损调整
    pids = list(products)
    for _ in range(rng.randrange(3)):
        pid = pids[rng.randrange(len(pids))]
        rv = rng.randrange(100000)
        if rv % 100 < 76:
            qty = -min(1 + rv % 4, max(0, products[pid]["Stock"]))
            if qty == 0:
                continue
            reason = ("包装破损报损", "盘点盘亏", "临期报损", "变质报损")[rv % 4]
        else:
            qty = 1 + rv % 3
            reason = ("盘点盘盈", "称重误差调整", "退货验收入库")[rv % 3]
        operator = "cashier" if rv % 5 == 0 else "admin"
        adjust_time = datetime.combine(day, dtime(10 + rv % 8, rv % 60))
        if adjust_time > now:
            adjust_time = now
        conn.execute(
            "INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator, AdjustTime) "
            "VALUES (?, ?, ?, ?, ?)",
            (pid, qty, reason, operator, adjust_time.strftime("%Y-%m-%d %H:%M:%S")),
        )
        products[pid]["Stock"] += qty

    for pid, item in products.items():
        conn.execute("UPDATE Products SET Stock = ? WHERE ProductID = ?", (item["Stock"], pid))

    return len(orders)


def ensure_demo_data(today=None, conn=None):
    """空库全量 seed；已有数据只补缺失日期。返回新增销售单数量。"""
    seed_mod = _seed_module()
    own_conn = conn is None
    with _REFRESH_LOCK:
        if own_conn:
            conn = sqlite3.connect(DB_PATH, timeout=10)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout = 5000")
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            products = conn.execute("SELECT COUNT(*) FROM Products").fetchone()[0]
            if products == 0:
                seed_mod.populate(conn)
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
                conn.commit()
                logger.info("演示数据库为空，已全量生成演示数据")
                return -1
            created = append_missing_days(conn, today)
            if created:
                logger.info("已补齐 %s 笔演示销售单", created)
            return created
        finally:
            if own_conn:
                conn.close()


def _daily_loop():
    while True:
        time.sleep(300)
        try:
            ensure_demo_data()
        except Exception:
            logger.exception("每日自动生成演示数据失败")


def start_daily_refresh():
    """启动后台线程，每 5 分钟检查一次是否跨天缺数据。"""
    global _DAILY_THREAD
    with _START_LOCK:
        if _DAILY_THREAD is not None:
            return
        _DAILY_THREAD = threading.Thread(target=_daily_loop, name="demo-refresh", daemon=True)
        _DAILY_THREAD.start()
