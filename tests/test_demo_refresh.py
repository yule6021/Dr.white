import os
import sqlite3
import tempfile
from datetime import date

import app
from supermarket import demo
from sql.seed_data import PRODUCTS


SCHEMA_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sql", "schema.sql")


def audit_bad(conn):
    return conn.execute(
        """
        SELECT COUNT(*) FROM Products p
        WHERE p.Stock <> p.InitialStock
          + IFNULL((SELECT SUM(Quantity) FROM PurchaseItems WHERE ProductID = p.ProductID), 0)
          - IFNULL((SELECT SUM(Quantity) FROM SaleItems WHERE ProductID = p.ProductID), 0)
          + IFNULL((SELECT SUM(Quantity) FROM Refunds WHERE ProductID = p.ProductID), 0)
          + IFNULL((SELECT SUM(Quantity) FROM StockAdjustments WHERE ProductID = p.ProductID), 0)
        """
    ).fetchone()[0]


def make_small_db():
    conn = sqlite3.connect(":memory:")
    conn.executescript(open(SCHEMA_PATH, encoding="utf-8").read())
    for pid, name, py, initials, cat, cost, price, unit in PRODUCTS[:12]:
        conn.execute(
            """
            INSERT INTO Products
                (ProductID, ProductName, Pinyin, PinyinInitials, Category,
                 PurchasePrice, SalePrice, Stock, InitialStock, Unit)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (pid, name, py, initials, cat, int(round(cost * 100)), int(round(price * 100)), 5, 5, unit),
        )
    conn.commit()
    return conn


def test_append_missing_days_is_incremental_and_balanced():
    conn = make_small_db()
    target_day = date(2026, 12, 22)

    created = demo.ensure_demo_data(today=target_day, conn=conn)
    assert created > 0
    sale_dates = [r[0][:10] for r in conn.execute("SELECT SaleTime FROM SalesOrders")]
    assert sale_dates and set(sale_dates) == {target_day.isoformat()}
    assert conn.execute("SELECT COUNT(*) FROM PurchaseOrders").fetchone()[0] > 0
    assert audit_bad(conn) == 0

    order_count = conn.execute("SELECT COUNT(*) FROM SalesOrders").fetchone()[0]
    assert demo.ensure_demo_data(today=target_day, conn=conn) == 0
    assert conn.execute("SELECT COUNT(*) FROM SalesOrders").fetchone()[0] == order_count
    assert audit_bad(conn) == 0
    conn.close()


def test_append_multiple_missing_days():
    conn = make_small_db()
    assert demo.ensure_demo_data(today=date(2026, 12, 22), conn=conn) > 0
    created = demo.ensure_demo_data(today=date(2026, 12, 24), conn=conn)
    assert created > 0
    dates = {r[0][:10] for r in conn.execute("SELECT DISTINCT substr(SaleTime, 1, 10) FROM SalesOrders")}
    assert dates == {"2026-12-22", "2026-12-23", "2026-12-24"}
    assert audit_bad(conn) == 0
    conn.close()


def test_empty_database_populates_demo_data():
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "empty.db")
        conn = sqlite3.connect(path)
        try:
            conn.executescript(open(SCHEMA_PATH, encoding="utf-8").read())
            created = demo.ensure_demo_data(conn=conn)
            assert created == -1
            assert conn.execute("SELECT COUNT(*) FROM Products").fetchone()[0] == 246
            assert conn.execute("SELECT COUNT(*) FROM Users").fetchone()[0] == 2
            assert conn.execute("SELECT COUNT(*) FROM SalesOrders").fetchone()[0] > 70000
            assert conn.execute("PRAGMA user_version").fetchone()[0] == app.SCHEMA_VERSION
            assert audit_bad(conn) == 0
        finally:
            conn.close()
