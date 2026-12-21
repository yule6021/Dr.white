import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal

try:
    import fcntl
except ImportError:
    fcntl = None

from .config import DB_PATH, MONEY_FIELDS, SCHEMA_PATH, SCHEMA_VERSION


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
