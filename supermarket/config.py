import os
from datetime import timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("DB_PATH") or os.path.join(BASE_DIR, "supermarket.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "sql", "schema.sql")
STATIC_DIR = os.path.join(BASE_DIR, "static")
SCHEMA_VERSION = 3

TOKEN_TTL = timedelta(hours=int(os.environ.get("TOKEN_TTL_HOURS", "12")))
PAY_TYPES = ("现金", "微信", "支付宝")

# 数据库中金额统一以「分」存储，接口层转换为元
MONEY_FIELDS = {
    "PurchasePrice", "SalePrice", "UnitPrice", "SubTotal", "TotalAmount",
    "RefundAmount", "SaleTotal", "RefundTotal",
    "TotalPurchaseCost", "TotalSaleRevenue",
}

# 反向代理（Caddy/Nginx）部署时设为 1
TRUST_PROXY = os.environ.get("TRUST_PROXY", "0") == "1"

# 演示模式：启动时及每天自动补齐缺失日期的演示数据（默认关闭）
DEMO_AUTO_DATA = os.environ.get("DEMO_AUTO_DATA", "0") == "1"

# 登录失败限流：单进程内存实现（与 waitress 单进程部署方式一致）
LOGIN_MAX_FAILURES = max(1, int(os.environ.get("LOGIN_MAX_FAILURES", "5")))
LOGIN_WINDOW = max(1, int(os.environ.get("LOGIN_WINDOW_SECONDS", "300")))
