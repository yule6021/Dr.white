from datetime import datetime

from flask import Blueprint, g, jsonify, request

from ..db import q_all, q_one, tx
from ..errors import ApiError
from ..security import admin_ok, login_ok
from ..validators import body, flag, integer, page_args, text, to_date

bp = Blueprint("refunds", __name__)

REASONS = [
    {
        "key": "quality", "label": "质量问题", "tone": "danger",
        "owner": "超市责任", "restock": False,
        "policy": "直接退款，退回商品不再上架，系统自动报损",
        "tags": [
            {"tag": "质量问题", "desc": "变质、异味、异物等"},
            {"tag": "商品破损", "desc": "包装破损、漏液、压坏"},
            {"tag": "临期退货", "desc": "临近或超过保质期"},
        ],
    },
    {
        "key": "mistake", "label": "超市差错", "tone": "warning",
        "owner": "超市责任", "restock": True,
        "policy": "非质量问题，退回商品可重新上架",
        "tags": [{"tag": "少发漏发", "desc": "收银漏装、少给顾客"}],
    },
    {
        "key": "customer", "label": "顾客原因", "tone": "info",
        "owner": "非超市责任", "restock": True,
        "policy": "商品完好，退回后可重新上架",
        "tags": [
            {"tag": "买错商品", "desc": "顾客选错口味、规格或商品"},
            {"tag": "顾客反悔", "desc": "购买后不想要了"},
        ],
    },
]
TAG_INFO = {
    t["tag"]: {"category": x["label"], "restock": x["restock"]}
    for x in REASONS for t in x["tags"]
}
OTHER_CAT = "其他"


# ---------- 退款 ----------
@bp.route("/api/refund-reasons", methods=["GET"])
@login_ok
def refund_reasons():
    return jsonify({"groups": REASONS, "custom_category": OTHER_CAT})


@bp.route("/api/refund", methods=["POST"])
@admin_ok
def add_refund():
    data = body()
    sid = integer(data.get("SaleID"), "原销售单号")
    pid = integer(data.get("ProductID"), "商品ID")
    qty = integer(data.get("Quantity"), "退款数量", min_value=1)
    tag = text(data.get("ReasonTag"), "退款原因标签", 20, required=False)
    note = text(data.get("ReasonNote") or data.get("Reason"), "退款原因备注", 100, required=False)
    operator = g.user["username"]
    if tag:
        if tag not in TAG_INFO:
            raise ApiError("退款原因标签不在预设分类中，请重新选择")
        reason, category, restock = tag, TAG_INFO[tag]["category"], TAG_INFO[tag]["restock"]
    else:
        if not note:
            raise ApiError("请选择退款原因标签；如无对应情况，请手动填写退款备注")
        reason, category = note, OTHER_CAT
        restock = flag(data["Restock"], "退回商品是否可上架") if data.get("Restock") is not None else True
    with tx() as cur:
        # 可退数量校验与退款记账在同一事务内，避免并发重复退款
        cur.execute(
            """
            SELECT si.Quantity AS SoldQty, si.UnitPrice AS UnitPriceCents, p.ProductName,
                   IFNULL(r.RefundedQty, 0) AS RefundedQty
            FROM SaleItems si
            JOIN Products p ON si.ProductID = p.ProductID
            LEFT JOIN (
                SELECT SaleID, ProductID, SUM(Quantity) AS RefundedQty FROM Refunds GROUP BY SaleID, ProductID
            ) r ON si.SaleID = r.SaleID AND si.ProductID = r.ProductID
            WHERE si.SaleID = ? AND si.ProductID = ?
            """,
            [sid, pid],
        )
        item = cur.fetchone()
        if not item:
            raise ApiError("原销售单中不存在该商品，无法退款")
        left = item["SoldQty"] - item["RefundedQty"]
        if qty > left:
            raise ApiError(f"退款数量超出可退数量，该商品剩余可退 {left} 件")
        price_cents = int(item["UnitPriceCents"])
        amount_cents = qty * price_cents
        cur.execute(
            """
            INSERT INTO Refunds (SaleID, ProductID, Quantity, RefundAmount, Reason, ReasonCategory, Restock, Operator)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (sid, pid, qty, amount_cents, reason, category, 1 if restock else 0, operator),
        )
        rid = cur.lastrowid
        aid = None
        if restock:
            cur.execute("UPDATE Products SET Stock = Stock + ? WHERE ProductID = ?", (qty, pid))
        else:
            # 不可上架：退款 +N 同时报损 -N，库存净不变
            cur.execute(
                "INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator) VALUES (?, ?, ?, ?)",
                (pid, -qty, f"退货下架报损（退款 #{rid}）", operator),
            )
            aid = cur.lastrowid
    return jsonify({
        "status": "success",
        "message": "退款办理成功",
        "report": {
            "RefundID": rid, "SaleID": sid, "ProductName": item["ProductName"],
            "Quantity": qty, "UnitPrice": round(price_cents / 100, 2),
            "RefundAmount": round(amount_cents / 100, 2),
            "Reason": reason, "ReasonCategory": category, "Restock": bool(restock),
            "StockChange": qty if restock else 0, "AdjustID": aid, "Operator": operator,
            "RefundTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    })


@bp.route("/api/refunds", methods=["GET"])
@login_ok
def refund_list():
    base = "SELECT r.*, p.ProductName FROM Refunds r JOIN Products p ON r.ProductID = p.ProductID"
    kw = (request.args.get("q") or "").strip()
    where, args = "", []
    if kw:
        like = f"%{kw}%"
        where = (" WHERE (p.ProductName LIKE ? OR r.Reason LIKE ? OR r.ReasonCategory LIKE ?"
                 " OR CAST(r.SaleID AS TEXT) LIKE ? OR CAST(r.RefundID AS TEXT) LIKE ?"
                 " OR r.Operator LIKE ? OR p.Pinyin LIKE ? OR p.PinyinInitials LIKE ?)")
        args = [like] * 8
    page, size = page_args()
    stat = q_one(
        """
        SELECT COUNT(*) AS n, IFNULL(SUM(r.RefundAmount), 0) AS amount,
               IFNULL(SUM(CASE WHEN r.Restock = 1 THEN 1 ELSE 0 END), 0) AS restocked,
               IFNULL(SUM(CASE WHEN r.Restock = 0 THEN 1 ELSE 0 END), 0) AS written
        FROM Refunds r JOIN Products p ON r.ProductID = p.ProductID
        """ + where,
        args,
    )
    total = int(stat["n"])
    pages = max(1, (total + size - 1) // size)
    page = min(page, pages)
    rows = q_all(
        base + where + " ORDER BY r.RefundTime DESC, r.RefundID DESC LIMIT ? OFFSET ?",
        args + [size, (page - 1) * size],
    )
    return jsonify({
        "items": rows, "page": page, "page_size": size, "total": total, "total_pages": pages,
        "total_amount": round(float(stat["amount"] or 0) / 100, 2),
        "restock_count": int(stat["restocked"] or 0), "writeoff_count": int(stat["written"] or 0),
    })


