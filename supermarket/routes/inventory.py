from datetime import datetime

from flask import Blueprint, g, jsonify

from ..db import tx
from ..errors import ApiError
from ..security import admin_ok
from ..validators import body, integer, text

bp = Blueprint("inventory", __name__)


# ---------- 库存调整 ----------
@bp.route("/api/stock-adjust", methods=["POST"])
@admin_ok
def adjust():
    data = body()
    pid = integer(data.get("ProductID"), "商品ID")
    qty = integer(data.get("Quantity"), "调整数量", min_value=None)
    if qty == 0:
        raise ApiError("调整数量不能为 0（盘盈填正数，报损/盘亏填负数）")
    reason = text(data.get("Reason"), "调整原因", 100)
    operator = g.user["username"]
    with tx() as cur:
        cur.execute("SELECT ProductName, Stock FROM Products WHERE ProductID = ?", [pid])
        p = cur.fetchone()
        if not p:
            raise ApiError("商品不存在", 404)
        before = int(p["Stock"])
        after = before + qty
        if after < 0:
            raise ApiError(f"调整后库存不能为负数：当前库存 {before}，调整数量 {qty}")
        cur.execute(
            "INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator) VALUES (?, ?, ?, ?)",
            (pid, qty, reason, operator),
        )
        aid = cur.lastrowid
        cur.execute(
            "UPDATE Products SET Stock = Stock + ? WHERE ProductID = ? AND Stock + ? >= 0",
            (qty, pid, qty),
        )
        if cur.rowcount != 1:
            raise ApiError("库存已变化，请刷新后重试")
    return jsonify({
        "status": "success",
        "message": "库存调整成功",
        "report": {
            "AdjustID": aid, "ProductID": pid, "ProductName": p["ProductName"],
            "Quantity": qty, "Reason": reason, "Operator": operator,
            "BeforeStock": before, "AfterStock": after,
            "AdjustTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    })


