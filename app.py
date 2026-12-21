# 超市货物管理与销售系统入口：应用实现位于 supermarket/ 包
import os

from supermarket import create_app
from supermarket.config import (
    DB_PATH, LOGIN_MAX_FAILURES, LOGIN_WINDOW, SCHEMA_VERSION,
)
from supermarket.db import DB_LOCK, fcntl, q_all, q_one, tx
from supermarket.security import LOGIN_FAILURES

app = create_app()

__all__ = [
    "app", "create_app", "DB_PATH", "DB_LOCK", "SCHEMA_VERSION",
    "LOGIN_FAILURES", "LOGIN_MAX_FAILURES", "LOGIN_WINDOW",
    "fcntl", "q_all", "q_one", "tx",
]


if __name__ == "__main__":
    from waitress import serve

    serve(
        app,
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8000")),
        threads=int(os.environ.get("THREADS", "8")),
    )
