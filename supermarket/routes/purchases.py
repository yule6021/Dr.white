from datetime import date, datetime

from flask import Blueprint, g, jsonify, request

from ..db import q_all, q_one, tx
from ..errors import ApiError
from ..security import admin_ok, login_ok
from ..validators import body, integer, money, money_cents, page_args, text, to_date

bp = Blueprint("purchases", __name__)


# ---------- 进货 ----------
@bp.route("/api/purchase", methods=["POST"])
@admin_ok
def add_purchase():
    data = body()
    supplier = text(data.get("Supplier"), "供应商", 50)
    operator = g.user["username"]
    items = data.get("Items")
    if not isinstance(items, list) or not items:
        raise ApiError("进货明细不能为空")
    cleaned = []
    lines = []
    total_cents = 0
    for i, item in enumerate(items, 1):
        pid = integer(item.get("ProductID"), f"第{i}行商品ID")
        qty = integer(item.get("Quantity"), f"第{i}行进货数量", min_value=1)
        price = money(item.get("UnitPrice"), f"第{i}行进货单价")
        price_cents = money_cents(item.get("UnitPrice"), f"第{i}行进货单价")
        pdate = to_date(item.get("ProduceDate"), f"第{i}行生产日期")
        shelf_raw = item.get("ShelfLifeDays")
        shelf = None if shelf_raw in (None, "") else integer(shelf_raw, f"第{i}行保质期天数", min_value=0)
        p = q_one("SELECT ProductName FROM Products WHERE ProductID = ?", [pid])
        if not p:
            raise ApiError(f"第{i}行商品不存在（ID={pid}）")
        if pdate and pdate > date.today():
            raise ApiError(f"第{i}行生产日期不能晚于今天")
        sub_cents = qty * price_cents
        total_cents += sub_cents
        produce_text = pdate.strftime("%Y-%m-%d") if pdate else None
        cleaned.append({
            "ProductID": pid, "ProductName": p["ProductName"], "Quantity": qty,
            "UnitPrice": price, "SubTotal": round(sub_cents / 100, 2),
            "ProduceDate": produce_text, "ShelfLifeDays": shelf,
        })
        lines.append((pid, qty, price_cents, produce_text, shelf))
    with tx() as cur:
        cur.execute(
            "INSERT INTO PurchaseOrders (Supplier, TotalAmount, Operator) VALUES (?, ?, ?)",
            (supplier, total_cents, operator),
        )
        oid = cur.lastrowid
        for pid, qty, price_cents, produce_text, shelf in lines:
            cur.execute(
                "INSERT INTO PurchaseItems (OrderID, ProductID, Quantity, UnitPrice, ProduceDate, ShelfLifeDays) VALUES (?, ?, ?, ?, ?, ?)",
                (oid, pid, qty, price_cents, produce_text, shelf),
            )
            cur.execute(
                "UPDATE Products SET Stock = Stock + ?, PurchasePrice = ? WHERE ProductID = ?",
                (qty, price_cents, pid),
            )
    return jsonify({
        "status": "success",
        "message": "进货单创建成功",
        "report": {
            "OrderID": oid, "Supplier": supplier, "Operator": operator,
            "TotalAmount": round(total_cents / 100, 2), "Items": cleaned,
            "OrderTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    })


@bp.route("/api/purchase", methods=["GET"])
@login_ok
def purchase_list():
    base = """
        SELECT po.OrderID, po.Supplier, po.TotalAmount, po.OrderTime, po.Operator,
               pi.ItemID, pi.ProductID, p.ProductName, pi.Quantity, pi.UnitPrice,
               pi.ProduceDate, pi.ShelfLifeDays, pi.ExpireDate
        FROM PurchaseOrders po
        JOIN PurchaseItems pi ON po.OrderID = pi.OrderID
        JOIN Products p ON pi.ProductID = p.ProductID
    """
    kw = (request.args.get("q") or "").strip()
    where, args = "", []
    if kw:
        like = f"%{kw}%"
        where = (" WHERE (p.ProductName LIKE ? OR po.Supplier LIKE ? OR CAST(po.OrderID AS TEXT) LIKE ?"
                 " OR p.Pinyin LIKE ? OR p.PinyinInitials LIKE ?)")
        args = [like] * 5
    page, size = page_args()
    stat = q_one(
        """
        SELECT COUNT(*) AS n, COUNT(DISTINCT po.OrderID) AS orders,
               IFNULL(SUM(pi.Quantity * pi.UnitPrice), 0) AS amount
        FROM PurchaseOrders po JOIN PurchaseItems pi ON po.OrderID = pi.OrderID
        JOIN Products p ON pi.ProductID = p.ProductID
        """ + where,
        args,
    )
    total = int(stat["n"])
    pages = max(1, (total + size - 1) // size)
    page = min(page, pages)
    rows = q_all(
        base + where + " ORDER BY po.OrderTime DESC, po.OrderID DESC, pi.ItemID ASC LIMIT ? OFFSET ?",
        args + [size, (page - 1) * size],
    )
    return jsonify({
        "items": rows, "page": page, "page_size": size, "total": total, "total_pages": pages,
        "order_count": int(stat["orders"]), "total_amount": round(float(stat["amount"] or 0) / 100, 2),
    })


