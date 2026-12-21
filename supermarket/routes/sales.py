from datetime import date, datetime, timedelta

from flask import Blueprint, g, jsonify, request

from ..config import PAY_TYPES
from ..db import q_all, q_one, tx
from ..errors import ApiError
from ..security import login_ok
from ..validators import body, integer, page_args, text, to_date

bp = Blueprint("sales", __name__)


@bp.route("/api/export/preview-sales", methods=["GET"])
@login_ok
def export_rows():
    start = request.args.get("start") or None
    end = request.args.get("end") or None
    if not start and not end:
        end = date.today().strftime("%Y-%m-%d")
        start = (date.today() - timedelta(days=6)).strftime("%Y-%m-%d")
    if start:
        to_date(start, "开始日期")
    if end:
        to_date(end, "结束日期")
    if start and end and start > end:
        raise ApiError("开始日期不能晚于结束日期")
    where = " WHERE 1=1"
    params = []
    if start:
        where += " AND so.SaleTime >= ?"
        params.append(start)
    if end:
        where += " AND so.SaleTime <= ?"
        params.append(f"{end} 23:59:59")
    count = q_one(
        "SELECT COUNT(*) AS C FROM SalesOrders so JOIN SaleItems si ON so.SaleID = si.SaleID" + where,
        params,
    )["C"]
    if int(count) > 30000:
        raise ApiError(f"当前日期范围共有 {int(count)} 条明细，超过单次导出上限 30000 条，请缩小日期范围分批导出")
    rows = q_all(
        """
        SELECT so.SaleID, so.TotalAmount, so.PayMethod, so.CustomerCount,
               so.SaleTime, so.Operator, p.ProductName, si.Quantity, si.UnitPrice, si.SubTotal
        FROM SalesOrders so
        JOIN SaleItems si ON so.SaleID = si.SaleID
        JOIN Products p ON si.ProductID = p.ProductID
        """
        + where + " ORDER BY so.SaleTime DESC, so.SaleID DESC, si.ItemID DESC",
        params,
    )
    return jsonify(rows)



# ---------- 收银与销售账单 ----------
@bp.route("/api/sale", methods=["POST"])
@login_ok
def add_sale():
    data = body()
    pay = text(data.get("PayMethod"), "支付方式", 20, required=False) or "现金"
    if pay not in PAY_TYPES:
        raise ApiError(f"支付方式必须为：{'/'.join(PAY_TYPES)}")
    customers = integer(data.get("CustomerCount", 1), "客流人数", min_value=1)
    operator = g.user["username"]
    items = data.get("Items")
    if not isinstance(items, list) or not items:
        raise ApiError("购物车为空，无法结算")
    # 合并重复商品，再按数据库当前售价和库存重算
    wanted = {}
    for i, item in enumerate(items, 1):
        pid = integer(item.get("ProductID"), f"第{i}行商品ID")
        qty = integer(item.get("Quantity"), f"第{i}行数量", min_value=1)
        wanted[pid] = wanted.get(pid, 0) + qty
    cleaned = []
    lines = []
    with tx() as cur:
        # 校验和扣减放在同一个 IMMEDIATE 事务内，避免并发收银把库存扣成负数
        total_cents = 0
        for pid, qty in wanted.items():
            cur.execute(
                "SELECT ProductName, SalePrice AS SalePriceCents, Stock FROM Products WHERE ProductID = ?",
                [pid],
            )
            p = cur.fetchone()
            if not p:
                raise ApiError(f"商品不存在（ID={pid}）")
            if qty > p["Stock"]:
                raise ApiError(f"商品「{p['ProductName']}」库存不足：剩余 {p['Stock']}，需 {qty}")
            price_cents = int(p["SalePriceCents"])
            sub_cents = qty * price_cents
            total_cents += sub_cents
            cleaned.append({
                "ProductID": pid, "ProductName": p["ProductName"], "Quantity": qty,
                "UnitPrice": round(price_cents / 100, 2),
                "SubTotal": round(sub_cents / 100, 2),
            })
            lines.append((pid, p["ProductName"], qty, price_cents, sub_cents))
        cur.execute(
            "INSERT INTO SalesOrders (TotalAmount, PayMethod, CustomerCount, Operator) VALUES (?, ?, ?, ?)",
            (total_cents, pay, customers, operator),
        )
        sid = cur.lastrowid
        for pid, name, qty, price_cents, sub_cents in lines:
            cur.execute(
                "INSERT INTO SaleItems (SaleID, ProductID, Quantity, UnitPrice, SubTotal) VALUES (?, ?, ?, ?, ?)",
                (sid, pid, qty, price_cents, sub_cents),
            )
            cur.execute(
                "UPDATE Products SET Stock = Stock - ? WHERE ProductID = ? AND Stock >= ?",
                (qty, pid, qty),
            )
            if cur.rowcount != 1:
                raise ApiError(f"商品「{name}」库存不足，请刷新后重试")
    return jsonify({
        "status": "success",
        "message": "收款成功",
        "report": {
            "SaleID": sid, "PayMethod": pay, "CustomerCount": customers, "Operator": operator,
            "TotalAmount": round(total_cents / 100, 2), "Items": cleaned,
            "SaleTime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        },
    })


@bp.route("/api/sales", methods=["GET"])
@login_ok
def sales_list():
    start = request.args.get("start") or None
    end = request.args.get("end") or None
    if start:
        to_date(start, "开始日期")
    if end:
        to_date(end, "结束日期")
        end = f"{end} 23:59:59"
    where = " WHERE 1=1"
    params = []
    if start:
        where += " AND so.SaleTime >= ?"
        params.append(start)
    if end:
        where += " AND so.SaleTime <= ?"
        params.append(end)
    base = """
        SELECT so.SaleID, so.TotalAmount, so.PayMethod, so.CustomerCount,
               so.SaleTime, so.Operator, si.ItemID, si.ProductID, p.ProductName,
               si.Quantity, si.UnitPrice, si.SubTotal
        FROM SalesOrders so
        JOIN SaleItems si ON so.SaleID = si.SaleID
        JOIN Products p ON si.ProductID = p.ProductID
    """
    page, size = page_args()
    stat = q_one(
        """
        SELECT COUNT(*) AS n, COUNT(DISTINCT so.SaleID) AS orders,
               IFNULL(SUM(si.SubTotal), 0) AS amount
        FROM SalesOrders so
        JOIN SaleItems si ON so.SaleID = si.SaleID
        JOIN Products p ON si.ProductID = p.ProductID
        """ + where,
        params,
    )
    total = int(stat["n"])
    pages = max(1, (total + size - 1) // size)
    page = min(page, pages)
    rows = q_all(
        base + where + " ORDER BY so.SaleTime DESC, so.SaleID DESC, si.ItemID DESC LIMIT ? OFFSET ?",
        params + [size, (page - 1) * size],
    )
    return jsonify({
        "items": rows, "page": page, "page_size": size, "total": total, "total_pages": pages,
        "order_count": int(stat["orders"]), "total_amount": round(float(stat["amount"] or 0) / 100, 2),
    })


@bp.route("/api/sales/orders", methods=["GET"])
@login_ok
def recent_orders():
    limit = min(integer(request.args.get("limit", 100), "返回条数", min_value=1), 300)
    return jsonify(q_all(
        """
        SELECT SaleID, TotalAmount, PayMethod, CustomerCount, SaleTime, Operator
        FROM SalesOrders ORDER BY SaleTime DESC, SaleID DESC LIMIT ?
        """,
        [limit],
    ))


@bp.route("/api/sales/<int:sid>/items", methods=["GET"])
@login_ok
def sale_items(sid):
    order = q_one("SELECT SaleID, TotalAmount, PayMethod, SaleTime FROM SalesOrders WHERE SaleID = ?", [sid])
    if not order:
        raise ApiError("销售单不存在", 404)
    items = q_all(
        """
        SELECT si.ProductID, p.ProductName, si.Quantity, si.UnitPrice, si.SubTotal,
               IFNULL(r.RefundedQty, 0) AS RefundedQty
        FROM SaleItems si
        JOIN Products p ON si.ProductID = p.ProductID
        LEFT JOIN (
            SELECT SaleID, ProductID, SUM(Quantity) AS RefundedQty FROM Refunds GROUP BY SaleID, ProductID
        ) r ON si.SaleID = r.SaleID AND si.ProductID = r.ProductID
        WHERE si.SaleID = ?
        """,
        [sid],
    )
    return jsonify({"order": order, "items": items})


