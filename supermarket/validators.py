import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from flask import request

from .errors import ApiError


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


def page_args():
    page = integer(request.args.get("page", 1), "页码", min_value=1)
    size = integer(request.args.get("page_size", 50), "每页条数", min_value=1)
    if size > 100:
        raise ApiError("每页条数不能超过100")
    return page, size


