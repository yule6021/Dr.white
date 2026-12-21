from datetime import date, datetime

from flask import Blueprint, g, jsonify

from ..db import q_all, q_one, tx
from ..errors import ApiError
from ..security import admin_ok, login_ok
from ..validators import body, integer, money, money_cents, text

bp = Blueprint("products", __name__)


@bp.route("/api/categories", methods=["GET"])
@login_ok
def categories():
    rows = q_all("SELECT DISTINCT Category FROM Products WHERE Category IS NOT NULL AND Category <> '' ORDER BY Category")
    return jsonify([r["Category"] for r in rows])


# ---------- 商品与批次 ----------
@bp.route("/api/products", methods=["GET"])
@login_ok
def products():
    return jsonify(q_all("SELECT * FROM Products ORDER BY ProductID"))


@bp.route("/api/products", methods=["POST"])
@admin_ok
def add_product():
    data = body()
    name = text(data.get("ProductName"), "商品名称", 50)
    category = text(data.get("Category"), "分类", 30, required=False) or "未分类"
    cost = money(data.get("PurchasePrice"), "进货单价")
    price = money(data.get("SalePrice"), "销售单价")
    cost_cents = money_cents(data.get("PurchasePrice"), "进货单价")
    price_cents = money_cents(data.get("SalePrice"), "销售单价")
    stock = integer(data.get("Stock", 0), "库存", min_value=0)
    unit = text(data.get("Unit"), "单位", 10, required=False) or "件"
    with tx() as cur:
        cur.execute(
            """
            INSERT INTO Products (ProductName, Category, PurchasePrice, SalePrice, Stock, InitialStock, Unit)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (name, category, cost_cents, price_cents, stock, unit),
        )
        pid = cur.lastrowid
        if stock:
            # 初始库存通过「期初建账」调整流水记录，保证库存变动有据可查
            cur.execute(
                "INSERT INTO StockAdjustments (ProductID, Quantity, Reason, Operator) VALUES (?, ?, ?, ?)",
                (pid, stock, "期初建账", g.user["username"]),
            )
    return jsonify({
        "status": "success",
        "message": "商品新增成功",
        "product": {
            "ProductID": pid, "ProductName": name, "Category": category,
            "PurchasePrice": cost, "SalePrice": price,
            "Stock": stock, "InitialStock": 0, "Unit": unit,
        },
    })


@bp.route("/api/products/<int:pid>", methods=["PUT"])
@admin_ok
def edit_product(pid):
    data = body()
    name = text(data.get("ProductName"), "商品名称", 50)
    category = text(data.get("Category"), "分类", 30, required=False) or "未分类"
    cost_cents = money_cents(data.get("PurchasePrice"), "进货单价")
    price_cents = money_cents(data.get("SalePrice"), "销售单价")
    unit = text(data.get("Unit"), "单位", 10, required=False) or "件"
    with tx() as cur:
        cur.execute("SELECT ProductID FROM Products WHERE ProductID = ?", [pid])
        if not cur.fetchone():
            raise ApiError("商品不存在", 404)
        cur.execute(
            """
            UPDATE Products
               SET ProductName = ?, Category = ?, PurchasePrice = ?, SalePrice = ?, Unit = ?
             WHERE ProductID = ?
            """,
            (name, category, cost_cents, price_cents, unit, pid),
        )
    return jsonify({
        "status": "success",
        "message": "商品信息已更新",
        "product": {
            "ProductID": pid, "ProductName": name, "Category": category,
            "PurchasePrice": money(data.get("PurchasePrice"), "进货单价"),
            "SalePrice": money(data.get("SalePrice"), "销售单价"),
            "Unit": unit,
        },
    })


@bp.route("/api/products/<int:pid>", methods=["DELETE"])
@admin_ok
def delete_product(pid):
    with tx() as cur:
        cur.execute(
            """
            SELECT p.Stock,
                   (SELECT COUNT(*) FROM PurchaseItems WHERE ProductID = p.ProductID)
                 + (SELECT COUNT(*) FROM SaleItems WHERE ProductID = p.ProductID)
                 + (SELECT COUNT(*) FROM Refunds WHERE ProductID = p.ProductID) AS n
            FROM Products p WHERE p.ProductID = ?
            """,
            [pid],
        )
        used = cur.fetchone()
        if not used:
            raise ApiError("商品不存在", 404)
        if used["n"] > 0:
            raise ApiError("该商品已有进货/销售/退款记录，不允许删除，可将库存调整为0")
        if used["Stock"] != 0:
            raise ApiError(f"该商品当前库存为 {used['Stock']}，请先调整为0再删除")
        # 仅剩库存调整流水时允许删除，用于纠正建档错误
        cur.execute("DELETE FROM StockAdjustments WHERE ProductID = ?", [pid])
        cur.execute("DELETE FROM Products WHERE ProductID = ?", [pid])
    return jsonify({"status": "success", "message": "商品已删除"})


@bp.route("/api/products/<int:pid>/batches", methods=["GET"])
@login_ok
def batches(pid):
    product = q_one(
        "SELECT ProductID, ProductName, Category, Unit, Stock, PurchasePrice, SalePrice FROM Products WHERE ProductID = ?",
        [pid],
    )
    if not product:
        raise ApiError("商品不存在", 404)
    rows = q_all(
        """
        SELECT ROW_NUMBER() OVER (ORDER BY po.OrderTime ASC, pi.ItemID ASC) AS BatchNo,
               pi.ItemID, pi.OrderID, po.Supplier, po.OrderTime, po.Operator,
               pi.Quantity, pi.UnitPrice, pi.ProduceDate, pi.ShelfLifeDays, pi.ExpireDate
        FROM PurchaseItems pi
        JOIN PurchaseOrders po ON po.OrderID = pi.OrderID
        WHERE pi.ProductID = ?
        ORDER BY po.OrderTime DESC, pi.ItemID DESC
        """,
        [pid],
    )
    today = date.today()
    for b in rows:
        if not b.get("ExpireDate"):
            b["DaysToExpire"] = None
            b["Status"] = "unknown"
            continue
        d = (datetime.strptime(str(b["ExpireDate"])[:10], "%Y-%m-%d").date() - today).days
        b["DaysToExpire"] = d
        b["Status"] = "expired" if d < 0 else ("expiring" if d <= 7 else "normal")
    latest = rows[0] if rows else None
    return jsonify({
        "product": product,
        "summary": {
            "batch_count": len(rows),
            "total_purchase_qty": sum(int(b["Quantity"] or 0) for b in rows),
            "total_purchase_amount": round(sum(float(b["UnitPrice"] or 0) * float(b["Quantity"] or 0) for b in rows), 2),
            "latest_order_time": latest["OrderTime"] if latest else None,
            "latest_batch_no": latest["BatchNo"] if latest else None,
            "latest_batch_expire": latest["ExpireDate"] if latest else None,
            "expired_count": sum(1 for b in rows if b["Status"] == "expired"),
            "expiring_count": sum(1 for b in rows if b["Status"] == "expiring"),
        },
        "batches": rows,
    })


