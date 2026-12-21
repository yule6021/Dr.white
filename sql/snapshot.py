"""生成可提交的 SQLite 数据库快照。

请先停止 app.py 服务，再在项目根目录执行：

    python sql/snapshot.py

脚本会先获取数据库锁，拒绝在服务运行期间执行；随后 checkpoint + VACUUM INTO
生成独立快照，并把主库设置为 WAL 模式，避免首次启动就改写受版本控制的文件。
"""
import os
import sqlite3
import sys

try:
    import fcntl
except ImportError:
    fcntl = None

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("DB_PATH") or os.path.join(BASE_DIR, "supermarket.db")
TMP_PATH = DB_PATH + ".snapshot"
LOCK_PATH = DB_PATH + ".lock"


def acquire_lock():
    if fcntl is None:
        return None
    lock_file = open(LOCK_PATH, "a+")
    try:
        fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        lock_file.close()
        raise SystemExit("数据库正在被服务进程使用，请先停止 app.py 再生成快照")
    return lock_file


def main():
    if not os.path.exists(DB_PATH):
        raise SystemExit(f"数据库不存在：{DB_PATH}")

    lock_file = acquire_lock()
    try:
        if os.path.exists(TMP_PATH):
            os.remove(TMP_PATH)

        conn = sqlite3.connect(DB_PATH, timeout=30)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            escaped = TMP_PATH.replace("'", "''")
            conn.execute(f"VACUUM INTO '{escaped}'")
        finally:
            conn.close()

        os.replace(TMP_PATH, DB_PATH)

        # VACUUM INTO 生成的库是 DELETE 模式，这里恢复 WAL，避免首次启动改写文件头
        conn = sqlite3.connect(DB_PATH, timeout=30)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
        finally:
            conn.close()
        for suffix in ("-wal", "-shm"):
            path = DB_PATH + suffix
            if os.path.exists(path):
                os.remove(path)

        print(f"快照完成：{DB_PATH}（schema_version={version}）")
    finally:
        if lock_file:
            lock_file.close()
    print("请确认服务已停止后再提交该文件。")


if __name__ == "__main__":
    sys.exit(main())
