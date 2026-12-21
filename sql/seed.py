"""重建 SQLite 演示数据库：建表 + 生成近一年进销存流水。

用法（在项目根目录）：
    python sql/seed.py

脚本会删除并重建默认的 supermarket.db（可用环境变量 DB_PATH 指定其他路径）。
"""
import math
import os
import random
import sqlite3
import sys

try:
    import fcntl
except ImportError:
    fcntl = None
from collections import defaultdict
from datetime import date, datetime, time, timedelta

from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from seed_data import LOW_STOCK, META, PRODUCTS, SUPPLIERS  # noqa: E402

DB_PATH = os.environ.get("DB_PATH") or os.path.join(BASE_DIR, "supermarket.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "sql", "schema.sql")
SCHEMA_VERSION = 3
LOCK_PATH = DB_PATH + ".lock"

TODAY = date.today()
START = TODAY - timedelta(days=364)
RNG = random.Random(20260101)

PAY_TYPES = ("现金", "微信", "支付宝")


def dt(value):
    return value.strftime("%Y-%m-%d %H:%M:%S")


def d(value):
    return value.strftime("%Y-%m-%d")


def acquire_db_lock():
    if fcntl is None:
        return None
    lock_file = open(LOCK_PATH, "a+")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock_file.close()
        raise SystemExit("数据库正在被服务进程使用，请先停止 app.py 再重建")
    return lock_file


def remove_db():
    for suffix in ("", "-wal", "-shm"):
        path = DB_PATH + suffix
        if os.path.exists(path):
            os.remove(path)


def create_schema(conn):
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        conn.executescript(f.read())


def seed_products(conn):
    # 数据库金额单位为分
    rows = [
        (pid, name, py, initials, cat, int(round(cost * 100)), int(round(price * 100)), unit)
        for pid, name, py, initials, cat, cost, price, unit in PRODUCTS
    ]
    conn.executemany(
        """
        INSERT INTO Products
            (ProductID, ProductName, Pinyin, PinyinInitials, Category,
             PurchasePrice, SalePrice, Stock, InitialStock, Unit)
        VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0, ?)
        """,
        rows,
    )
    admin_password = os.environ.get("ADMIN_PASSWORD", "Admin@123")
    cashier_password = os.environ.get("CASHIER_PASSWORD", "Cashier@123")
    for label, password in (("ADMIN_PASSWORD", admin_password), ("CASHIER_PASSWORD", cashier_password)):
        if not 8 <= len(password) <= 200:
            raise SystemExit(f"{label} 长度必须在 8 到 200 个字符之间")
    conn.executemany(
        "INSERT INTO Users (Username, Password, Role) VALUES (?, ?, ?)",
        [
            ("admin", generate_password_hash(admin_password, method="pbkdf2:sha256"), "管理员"),
            ("cashier", generate_password_hash(cashier_password, method="pbkdf2:sha256"), "收银员"),
        ],
    )


def build_orders():
    """按工作日/周末、节假日旺季和 ±10% 波动生成一年的销售单。"""
    now = datetime.now()
    rows = []
    for i in range(365):
        day = START + timedelta(days=i)
        weekday = 260 if (day - date(2023, 1, 1)).days % 7 in (0, 6) else 180
        if day.month in (1, 2):
            seasonal = 1.16
        elif day.month in (6, 7, 8):
            seasonal = 1.10
        elif day.month in (11, 12):
            seasonal = 1.08
        else:
            seasonal = 1.00
        jitter = 1 + (RNG.randint(0, 20) - 10) / 100
        count = int(weekday * seasonal * jitter)

        if day == TODAY:
            elapsed = int((now - datetime.combine(day, time(8, 0))).total_seconds())
            span = max(600, elapsed)
        else:
            span = 50400

        for _ in range(count):
            sale_time = datetime.combine(day, time(8, 0)) + timedelta(seconds=RNG.randrange(span))
            r = RNG.randrange(100)
            pay = PAY_TYPES[0] if r < 30 else PAY_TYPES[1] if r < 74 else PAY_TYPES[2]
            rc = RNG.randrange(100)
            customers = 1 if rc < 46 else 2 if rc < 78 else 3 if rc < 93 else 4
            operator = "cashier" if RNG.randrange(100) < 95 else "admin"
            rs = RNG.randrange(100)
            slots = 1 if rs < 6 else 2 if rs < 34 else 3 if rs < 66 else 4 if rs < 88 else 5
            rows.append((sale_time, pay, customers, operator, slots))

    rows.sort(key=lambda x: x[0])
    return rows


def build_sales(orders):
    """按商品热度权重选品，生成销售单、销售明细和退款记录。"""
    prices = {p[0]: int(round(p[6] * 100)) for p in PRODUCTS}
    ticket = []
    for pid, (_, weight) in META.items():
        ticket.extend([pid] * weight)

    now = datetime.now()
    sale_rows, item_rows = [], []
    refund_seed = []
    sold = defaultdict(int)

    for sale_id, (sale_time, pay, customers, operator, slots) in enumerate(orders, 1):
        counts = defaultdict(int)
        for _ in range(slots):
            pid = ticket[RNG.randrange(len(ticket))]
            rq = RNG.randrange(100)
            qty = 1 if rq < 74 else 2 if rq < 94 else 3
            counts[pid] += qty

        total = 0
        for pid, qty in counts.items():
            unit_price = prices[pid]
            sub_total = qty * unit_price
            total += sub_total
            item_rows.append((sale_id, pid, qty, unit_price, sub_total, sale_time))
            sold[pid] += qty
        sale_rows.append((sale_id, total, pay, customers, dt(sale_time), operator))

    # 约 1% 的销售明细产生退货，每笔退 1 件
    reasons = ("质量问题", "商品破损", "临期退货", "买错商品", "少发漏发", "顾客反悔")
    for sale_id, pid, _qty, unit_price, _sub_total, sale_time in item_rows:
        if RNG.randrange(100) != 0:
            continue
        idx = RNG.randrange(6)
        reason = reasons[idx]
        if idx <= 2:
            category, restock = "质量问题", 0
        elif idx == 4:
            category, restock = "超市差错", 1
        else:
            category, restock = "顾客原因", 1
        refund_time = min(sale_time + timedelta(hours=2 + RNG.randrange(46)), now)
        operator = "admin" if RNG.randrange(10) == 2 else "cashier"
        refund_seed.append(
            (refund_time, sale_id, pid, unit_price, reason, category, restock, operator)
        )

    refund_seed.sort(key=lambda x: (x[0], x[1], x[2]))
    refund_rows = [
        (rid, sale_id, pid, 1, amount, reason, category, restock, dt(refund_time), operator)
        for rid, (refund_time, sale_id, pid, amount, reason, category, restock, operator)
        in enumerate(refund_seed, 1)
    ]
    return sale_rows, item_rows, refund_rows, sold


def build_adjustments(refund_rows):
    """72 笔常规盘点/报损 + 质量问题退货的自动报损流水。"""
    rows = []
    for n in range(72):
        pid = RNG.randint(1, 246)
        rv = RNG.randrange(100000)
        negative = rv % 100 < 76
        qty = -(1 + rv % 4) if negative else 1 + rv % 3
        if negative:
            reason = ("包装破损报损", "盘点盘亏", "临期报损", "变质报损")[rv % 4]
        else:
            reason = ("盘点盘盈", "称重误差调整", "退货验收入库")[rv % 3]
        operator = "cashier" if rv % 5 == 0 else "admin"
        adjust_time = datetime.combine(START + timedelta(days=3 + n * 5), time(10 + rv % 8, rv % 60))
        rows.append((pid, qty, reason, operator, dt(adjust_time)))

    for refund_id, _sid, pid, qty, _amount, _reason, _cat, _restock, refund_time, operator in refund_rows:
        if _restock:
            continue
        adjust_time = datetime.strptime(refund_time, "%Y-%m-%d %H:%M:%S") + timedelta(minutes=5)
        rows.append((pid, -qty, f"退货下架报损（退款 #{refund_id}）", operator, dt(adjust_time)))
    return rows


def build_plan(sold, refund_rows, adj_rows):
    """根据销量倒推期初库存、总进货量与目标期末库存，保证账实勾稽成立。"""
    refund_qty = defaultdict(int)
    for row in refund_rows:
        refund_qty[row[2]] += row[3]
    adj_qty = defaultdict(int)
    for row in adj_rows:
        adj_qty[row[0]] += row[1]

    plan = {}
    for pid in range(1, 247):
        sold_qty = sold.get(pid, 0)
        net = sold_qty - refund_qty.get(pid, 0)
        daily = net / 365.0
        if pid in LOW_STOCK:
            final_stock = LOW_STOCK[pid]
        elif daily * (6 + pid % 4) < 12:
            final_stock = 12 + pid % 5
        else:
            final_stock = int(daily * (6 + pid % 4))

        purchase_default = int(math.floor(net * (0.855 + (pid % 6) * 0.012)))
        initial_calc = final_stock + net - purchase_default - adj_qty.get(pid, 0)
        if initial_calc < 0:
            purchase_qty = final_stock + net - adj_qty.get(pid, 0)
            initial_stock = 0
        else:
            purchase_qty = purchase_default
            initial_stock = initial_calc
        plan[pid] = (final_stock, purchase_qty, initial_stock)
    return plan


def build_purchases(plan):
    """生鲜/乳品/肉禽蛋/烘焙每周配送 2 次，其余每周 1 次。"""
    category_products = defaultdict(list)
    prices = {}
    for pid, _name, _py, _ini, cat, _cost, price, _unit in PRODUCTS:
        category_products[cat].append(pid)
        prices[pid] = int(round(price * 100))

    deliveries = []
    for category, supplier, per_week, offset1, offset2 in SUPPLIERS:
        dates = []
        for week in range(52):
            dates.append(START + timedelta(days=week * 7 + offset1))
            if per_week == 2:
                dates.append(START + timedelta(days=week * 7 + offset2))
        count = len(dates)

        for pid in category_products[category]:
            _final, purchase_qty, _initial = plan[pid]
            if purchase_qty <= 0:
                continue
            base, remainder = divmod(purchase_qty, count)
            for idx, delivery_date in enumerate(dates):
                qty = base + (1 if idx >= count - remainder else 0)
                if qty <= 0:
                    continue
                produce_date = delivery_date - timedelta(days=RNG.randrange(2))
                deliveries.append(
                    (supplier, delivery_date, pid, qty, prices[pid], d(produce_date), META[pid][0])
                )

    grouped = defaultdict(int)
    for supplier, delivery_date, _pid, qty, price, _produce, _shelf in deliveries:
        grouped[(supplier, delivery_date)] += qty * price

    orders = []
    for (supplier, delivery_date), total in grouped.items():
        order_time = datetime.combine(
            delivery_date, time(7, 0)
        ) + timedelta(minutes=30 + RNG.randrange(90))
        operator = "cashier" if RNG.randrange(4) == 0 else "admin"
        orders.append((order_time, supplier, delivery_date, total, operator))
    orders.sort(key=lambda x: (x[0], x[1], x[2]))

    order_map = {}
    order_rows, item_rows = [], []
    for order_id, (order_time, supplier, delivery_date, total, operator) in enumerate(orders, 1):
        order_map[(supplier, delivery_date)] = order_id
        order_rows.append((order_id, supplier, total, operator, dt(order_time)))
    for supplier, delivery_date, pid, qty, price, produce_date, shelf in deliveries:
        item_rows.append((order_map[(supplier, delivery_date)], pid, qty, price, produce_date, shelf))
    return order_rows, item_rows


def main():
    if not os.path.exists(SCHEMA_PATH):
        raise SystemExit(f"找不到建表脚本：{SCHEMA_PATH}")

    lock_file = acquire_db_lock()
    print(f"重建数据库：{DB_PATH}")
    remove_db()

    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("PRAGMA journal_mode = MEMORY")
        conn.execute("PRAGMA synchronous = OFF")
        conn.execute("PRAGMA foreign_keys = ON")
        create_schema(conn)

        seed_products(conn)
        orders = build_orders()
        sale_rows, item_rows, refund_rows, sold = build_sales(orders)
        adj_rows = build_adjustments(refund_rows)
        plan = build_plan(sold, refund_rows, adj_rows)
        purchase_orders, purchase_items = build_purchases(plan)

        conn.executemany(
            "UPDATE Products SET Stock = ?, InitialStock = ? WHERE ProductID = ?",
            [(final, initial, pid) for pid, (final, _p, initial) in plan.items()],
        )
        conn.executemany(
            """
            INSERT INTO PurchaseOrders (OrderID, Supplier, TotalAmount, Operator, OrderTime)
            VALUES (?, ?, ?, ?, ?)
            """,
            purchase_orders,
        )
        conn.executemany(
            """
            INSERT INTO PurchaseItems
                (OrderID, ProductID, Quantity, UnitPrice, ProduceDate, ShelfLifeDays)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            purchase_items,
        )
        conn.executemany(
            """
            INSERT INTO SalesOrders
                (SaleID, TotalAmount, PayMethod, CustomerCount, SaleTime, Operator)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            sale_rows,
        )
        conn.executemany(
            """
            INSERT INTO SaleItems (SaleID, ProductID, Quantity, UnitPrice, SubTotal)
            VALUES (?, ?, ?, ?, ?)
            """,
            [(sid, pid, qty, price, sub) for sid, pid, qty, price, sub, _t in item_rows],
        )
        conn.executemany(
            """
            INSERT INTO Refunds
                (RefundID, SaleID, ProductID, Quantity, RefundAmount, Reason,
                 ReasonCategory, Restock, RefundTime, Operator)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            refund_rows,
        )
        conn.executemany(
            """
            INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator, AdjustTime)
            VALUES (?, ?, ?, ?, ?)
            """,
            adj_rows,
        )
        conn.commit()
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("ANALYZE")
        conn.commit()

        counts = {}
        for table in (
            "Products", "Users", "PurchaseOrders", "PurchaseItems",
            "SalesOrders", "SaleItems", "Refunds", "StockAdjustments",
        ):
            counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()
        if lock_file:
            lock_file.close()

    print("商品：{Products}，用户：{Users}".format(**counts))
    print("进货单：{PurchaseOrders}，进货明细：{PurchaseItems}".format(**counts))
    print("销售单：{SalesOrders}，销售明细：{SaleItems}".format(**counts))
    print("退款：{Refunds}，库存调整：{StockAdjustments}".format(**counts))
    print(f"完成，数据库文件：{DB_PATH}")


if __name__ == "__main__":
    main()
