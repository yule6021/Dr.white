"""生成可提交的 SQLite 数据库快照。

请先停止 app.py 服务，再在项目根目录执行：

    python sql/snapshot.py

脚本会执行 WAL checkpoint 和 VACUUM INTO，把当前数据合并到一个独立的
supermarket.db 中，避免只提交主库文件、漏掉 WAL 里的最新事务。
"""
import os
import sqlite3
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("DB_PATH") or os.path.join(BASE_DIR, "supermarket.db")
TMP_PATH = DB_PATH + ".snapshot"


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"数据库不存在：{DB_PATH}")
    if os.path.exists(TMP_PATH):
        os.remove(TMP_PATH)

    conn = sqlite3.connect(DB_PATH, timeout=30)
    try:
        busy, _log, _done = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if busy:
            print("提示：数据库当前有活动连接，快照可能不包含尚未提交的写入。")
        escaped = TMP_PATH.replace("'", "''")
        conn.execute(f"VACUUM INTO '{escaped}'")
    finally:
        conn.close()

    os.replace(TMP_PATH, DB_PATH)
    for suffix in ("-wal", "-shm"):
        path = DB_PATH + suffix
        if os.path.exists(path):
            os.remove(path)
    print(f"快照完成：{DB_PATH}")
    print("请确认服务已停止后再提交该文件。")


if __name__ == "__main__":
    sys.exit(main())
