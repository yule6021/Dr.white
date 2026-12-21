import os
import sqlite3
import subprocess
import sys
import tempfile

import pytest

import app
from conftest import ROOT


def copy_database(source, target):
    src = sqlite3.connect(source)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def run_script(script, db_path, env=None):
    merged = os.environ.copy()
    merged["DB_PATH"] = str(db_path)
    if env:
        merged.update(env)
    return subprocess.run(
        [sys.executable, script],
        cwd=str(ROOT),
        env=merged,
        capture_output=True,
        text=True,
    )


@pytest.mark.skipif(app.fcntl is None, reason="Windows 开发环境没有 fcntl")
def test_seed_and_snapshot_refuse_while_service_is_running():
    for script in ("sql/seed.py", "sql/snapshot.py"):
        result = run_script(script, app.DB_PATH)
        assert result.returncode != 0, script
        assert "正在被服务进程使用" in (result.stdout + result.stderr)


def test_snapshot_produces_consistent_wal_database():
    with tempfile.TemporaryDirectory() as tmp:
        target = os.path.join(tmp, "snapshot.db")
        copy_database(app.DB_PATH, target)

        result = run_script("sql/snapshot.py", target)
        assert result.returncode == 0, result.stdout + result.stderr
        assert not os.path.exists(target + "-wal")
        assert not os.path.exists(target + "-shm")

        conn = sqlite3.connect(target)
        try:
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert conn.execute("PRAGMA user_version").fetchone()[0] == app.SCHEMA_VERSION
            assert conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
            assert conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='Sessions'").fetchone()[0] == 1
        finally:
            conn.close()


def test_seed_builds_balanced_demo_database():
    with tempfile.TemporaryDirectory() as tmp:
        target = os.path.join(tmp, "seed.db")
        result = run_script(
            "sql/seed.py",
            target,
            env={"ADMIN_PASSWORD": "Admin@123", "CASHIER_PASSWORD": "Cashier@123"},
        )
        assert result.returncode == 0, result.stdout + result.stderr

        conn = sqlite3.connect(target)
        try:
            assert conn.execute("PRAGMA user_version").fetchone()[0] == app.SCHEMA_VERSION
            assert conn.execute("SELECT COUNT(*) FROM Products").fetchone()[0] == 246
            assert conn.execute("SELECT COUNT(*) FROM SalesOrders").fetchone()[0] > 70000
            assert conn.execute("SELECT COUNT(*) FROM Sessions").fetchone()[0] == 0
            users = dict(conn.execute("SELECT Username, Password FROM Users").fetchall())
            assert users["admin"].startswith("pbkdf2:")
            assert users["cashier"].startswith("pbkdf2:")

            bad = conn.execute(
                """
                SELECT COUNT(*) FROM Products p
                WHERE p.Stock <> p.InitialStock
                  + IFNULL((SELECT SUM(Quantity) FROM PurchaseItems WHERE ProductID = p.ProductID), 0)
                  - IFNULL((SELECT SUM(Quantity) FROM SaleItems WHERE ProductID = p.ProductID), 0)
                  + IFNULL((SELECT SUM(Quantity) FROM Refunds WHERE ProductID = p.ProductID), 0)
                  + IFNULL((SELECT SUM(Quantity) FROM StockAdjustments WHERE ProductID = p.ProductID), 0)
                """
            ).fetchone()[0]
            assert bad == 0
        finally:
            conn.close()


def test_old_schema_version_is_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        target = os.path.join(tmp, "old.db")
        copy_database(app.DB_PATH, target)
        conn = sqlite3.connect(target)
        try:
            conn.execute("PRAGMA user_version = 0")
            conn.commit()
        finally:
            conn.close()

        env = os.environ.copy()
        env["DB_PATH"] = target
        result = subprocess.run(
            [sys.executable, "-c", "import app"],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode != 0
        assert "数据库结构版本不匹配" in (result.stdout + result.stderr)
