from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request

from ..db import q_all, q_one
from ..security import login_ok
from ..validators import to_date

bp = Blueprint("stats", __name__)


@bp.route("/api/stats/operator-stat", methods=["GET"])
@login_ok
def operator_stats():
    start = request.args.get("start") or "2000-01-01"
    end = request.args.get("end") or "2099-12-31"
    to_date(start, "开始日期")
    to_date(end, "结束日期")
    rows = q_all(
        """
        SELECT u.Username,
               IFNULL(s.SaleCount, 0) AS SaleCount,
               IFNULL(s.SaleTotal, 0) AS SaleTotal,
               IFNULL(r.RefundCount, 0) AS RefundCount,
               IFNULL(r.RefundTotal, 0) AS RefundTotal
        FROM Users u
        LEFT JOIN (
            SELECT Operator, COUNT(SaleID) AS SaleCount, SUM(TotalAmount) AS SaleTotal
            FROM SalesOrders WHERE SaleTime BETWEEN ? AND ? GROUP BY Operator
        ) s ON u.Username = s.Operator
        LEFT JOIN (
            SELECT Operator, COUNT(RefundID) AS RefundCount, SUM(RefundAmount) AS RefundTotal
            FROM Refunds WHERE RefundTime BETWEEN ? AND ? GROUP BY Operator
        ) r ON u.Username = r.Operator
        """,
        [start, f"{end} 23:59:59", start, f"{end} 23:59:59"],
    )
    return jsonify(rows)



# ---------- 看板与货款审核 ----------
@bp.route("/api/stats/purchase-vs-sale", methods=["GET"])
@login_ok
def audit_rows():
    return jsonify(q_all(
        """
        SELECT p.ProductID, p.ProductName, p.Pinyin, p.PinyinInitials,
               p.InitialStock, p.Stock AS CurrentStock,
               IFNULL(i.qty, 0) AS TotalPurchaseQty, IFNULL(i.cost, 0) AS TotalPurchaseCost,
               IFNULL(s.qty, 0) AS TotalSaleQty, IFNULL(s.amount, 0) AS TotalSaleRevenue,
               IFNULL(r.qty, 0) AS RefundQty, IFNULL(a.qty, 0) AS AdjustQty
        FROM Products p
        LEFT JOIN (
            SELECT ProductID, SUM(Quantity) AS qty, SUM(Quantity * UnitPrice) AS cost
            FROM PurchaseItems GROUP BY ProductID
        ) i ON p.ProductID = i.ProductID
        LEFT JOIN (
            SELECT si.ProductID, SUM(si.Quantity) AS qty, SUM(si.SubTotal) AS amount
            FROM SaleItems si JOIN SalesOrders so ON si.SaleID = so.SaleID GROUP BY si.ProductID
        ) s ON p.ProductID = s.ProductID
        LEFT JOIN (
            SELECT ProductID, SUM(Quantity) AS qty FROM Refunds GROUP BY ProductID
        ) r ON p.ProductID = r.ProductID
        LEFT JOIN (
            SELECT ProductID, SUM(Quantity) AS qty FROM StockAdjustments GROUP BY ProductID
        ) a ON p.ProductID = a.ProductID
        ORDER BY p.ProductID
        """
    ))


def day_stats(day):
    d0 = day.strftime("%Y-%m-%d")
    d1 = (day + timedelta(days=1)).strftime("%Y-%m-%d")
    sale = q_one(
        """
        SELECT IFNULL(SUM(TotalAmount), 0) AS sales, COUNT(*) AS orders,
               IFNULL(SUM(CustomerCount), 0) AS customers
        FROM SalesOrders WHERE SaleTime >= ? AND SaleTime < ?
        """,
        [d0, d1],
    )
    refund = q_one(
        "SELECT IFNULL(SUM(RefundAmount), 0) AS amount, COUNT(*) AS cnt FROM Refunds WHERE RefundTime >= ? AND RefundTime < ?",
        [d0, d1],
    )
    return {
        "sales": round(int(sale["sales"] or 0) / 100, 2),
        "orders": int(sale["orders"] or 0),
        "customers": int(sale["customers"] or 0),
        "refund_amount": round(int(refund["amount"] or 0) / 100, 2),
        "refund_count": int(refund["cnt"] or 0),
    }


def trend_days(today):
    start = today - timedelta(days=29)
    end = today + timedelta(days=1)
    rows = q_all(
        """
        SELECT date(SaleTime) AS d, SUM(TotalAmount) AS sales,
               COUNT(*) AS orders, SUM(CustomerCount) AS customers
        FROM SalesOrders WHERE SaleTime >= ? AND SaleTime < ?
        GROUP BY date(SaleTime)
        """,
        [start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")],
    )
    by_day = {str(r["d"])[:10]: r for r in rows}
    points = []
    for i in range(30):
        d = start + timedelta(days=i)
        key = d.strftime("%Y-%m-%d")
        r = by_day.get(key)
        points.append({
            "label": f"{d.strftime('%m-%d')} 周{'一二三四五六日'[d.weekday()]}",
            "date": key,
            "sales": round(int(r["sales"] or 0) / 100, 2) if r else 0.0,
            "orders": int(r["orders"]) if r else 0,
            "customers": int(r["customers"]) if r else 0,
        })
    return points


def trend_months(today):
    months = []
    y, m = today.year, today.month
    for _ in range(12):
        months.append((y, m))
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    months.reverse()
    start = date(months[0][0], months[0][1], 1).strftime("%Y-%m-%d")
    end = (today + timedelta(days=1)).strftime("%Y-%m-%d")
    rows = q_all(
        """
        SELECT CAST(strftime('%Y', SaleTime) AS INTEGER) AS y,
               CAST(strftime('%m', SaleTime) AS INTEGER) AS m,
               SUM(TotalAmount) AS sales,
               COUNT(*) AS orders, SUM(CustomerCount) AS customers
        FROM SalesOrders WHERE SaleTime >= ? AND SaleTime < ?
        GROUP BY strftime('%Y', SaleTime), strftime('%m', SaleTime)
        """,
        [start, end],
    )
    by_month = {(int(r["y"]), int(r["m"])): r for r in rows}
    points = []
    for yy, mm in months:
        r = by_month.get((yy, mm))
        points.append({
            "label": f"{yy}-{mm:02d}",
            "sales": round(int(r["sales"] or 0) / 100, 2) if r else 0.0,
            "orders": int(r["orders"]) if r else 0,
            "customers": int(r["customers"]) if r else 0,
        })
    return points


@bp.route("/api/stats/dashboard", methods=["GET"])
@login_ok
def dashboard():
    today = date.today()
    year_start = today - timedelta(days=364)
    ys = year_start.strftime("%Y-%m-%d")
    ye = (today + timedelta(days=1)).strftime("%Y-%m-%d")
    year_sale = q_one(
        """
        SELECT IFNULL(SUM(TotalAmount), 0) AS sales, COUNT(*) AS orders,
               IFNULL(SUM(CustomerCount), 0) AS customers
        FROM SalesOrders WHERE SaleTime >= ? AND SaleTime < ?
        """,
        [ys, ye],
    )
    year_refund = q_one(
        "SELECT IFNULL(SUM(RefundAmount), 0) AS amount, COUNT(*) AS cnt FROM Refunds WHERE RefundTime >= ? AND RefundTime < ?",
        [ys, ye],
    )
    year_cost = q_one(
        """
        SELECT IFNULL(SUM(si.Quantity * p.PurchasePrice), 0) AS cost
        FROM SaleItems si
        JOIN SalesOrders so ON so.SaleID = si.SaleID
        JOIN Products p ON p.ProductID = si.ProductID
        WHERE so.SaleTime >= ? AND so.SaleTime < ?
        """,
        [ys, ye],
    )
    sales_cents = int(year_sale["sales"] or 0)
    refund_cents = int(year_refund["amount"] or 0)
    cost_cents = int(year_cost["cost"] or 0)
    recs = restock_data()
    low = q_all("SELECT ProductID, ProductName, Category, Stock, Unit, SalePrice FROM Products WHERE Stock <= 10 ORDER BY Stock ASC, ProductID ASC")
    expiring = sorted(
        [
            {
                "ProductID": r["ProductID"], "ProductName": r["ProductName"],
                "CurrentStock": r["CurrentStock"], "NearestExpireDate": r["NearestExpireDate"],
                "DaysToExpire": r["DaysToExpire"],
            }
            for r in recs
            if r["DaysToExpire"] is not None and r["DaysToExpire"] <= 7
        ],
        key=lambda x: x["DaysToExpire"],
    )
    return jsonify({
        "today": day_stats(today),
        "yesterday": day_stats(today - timedelta(days=1)),
        "year": {
            "start_date": ys, "end_date": today.strftime("%Y-%m-%d"),
            "sales": round(sales_cents / 100, 2),
            "net_income": round((sales_cents - refund_cents - cost_cents) / 100, 2),
            "orders": int(year_sale["orders"] or 0),
            "customers": int(year_sale["customers"] or 0),
            "refund_amount": round(refund_cents / 100, 2),
            "refund_count": int(year_refund["cnt"] or 0),
        },
        "trends": {"30d": trend_days(today), "12m": trend_months(today)},
        "low_stock": low,
        "expiring": expiring,
    })


# ---------- 进货推荐 ----------
def restock_data():
    # 近 7 天日均销量
    avg_rows = q_all(
        """
        SELECT si.ProductID, SUM(si.Quantity) / 7.0 AS avg_qty
        FROM SaleItems si
        JOIN SalesOrders so ON si.SaleID = so.SaleID
        WHERE so.SaleTime >= datetime('now', 'localtime', '-7 days')
        GROUP BY si.ProductID
        """
    )
    avg_map = {r["ProductID"]: float(r["avg_qty"] or 0) for r in avg_rows}
    max_avg = max(avg_map.values()) or 1.0
    rows = q_all(
        """
        SELECT p.ProductID, p.ProductName, p.Stock, p.PurchasePrice AS PurchasePriceCents,
               (
                   SELECT pi.ExpireDate
                   FROM PurchaseItems pi JOIN PurchaseOrders po ON po.OrderID = pi.OrderID
                   WHERE pi.ProductID = p.ProductID
                   ORDER BY po.OrderTime DESC, pi.ItemID DESC
                   LIMIT 1
               ) AS LastExpire
        FROM Products p
        ORDER BY p.ProductID
        """
    )
    # 按先进先出估算批次剩余量，拆分未过期库存与已过期库存
    fifo_rows = q_all(
        """
        WITH b AS (
            SELECT pi.ProductID, pi.Quantity, pi.ExpireDate,
                   SUM(pi.Quantity) OVER (
                       PARTITION BY pi.ProductID ORDER BY po.OrderTime, pi.ItemID
                       ROWS UNBOUNDED PRECEDING
                   ) AS cum
            FROM PurchaseItems pi
            JOIN PurchaseOrders po ON po.OrderID = pi.OrderID
        ), t AS (
            SELECT ProductID, SUM(Quantity) AS total FROM b GROUP BY ProductID
        ), r AS (
            SELECT b.ProductID, t.total, b.ExpireDate,
                   CASE WHEN b.cum - (t.total - p.Stock) <= 0 THEN 0
                        WHEN b.cum - (t.total - p.Stock) >= b.Quantity THEN b.Quantity
                        ELSE b.cum - (t.total - p.Stock) END AS left_qty
            FROM b
            JOIN t ON t.ProductID = b.ProductID
            JOIN Products p ON p.ProductID = b.ProductID
        )
        SELECT ProductID, MAX(total) AS total,
               SUM(CASE WHEN ExpireDate IS NOT NULL AND ExpireDate < date('now', 'localtime')
                        THEN left_qty ELSE 0 END) AS expired_left,
               SUM(CASE WHEN ExpireDate IS NULL OR ExpireDate >= date('now', 'localtime')
                        THEN left_qty ELSE 0 END) AS valid_left
        FROM r
        GROUP BY ProductID
        """
    )
    fifo_map = {
        r["ProductID"]: (int(r["expired_left"] or 0), int(r["valid_left"] or 0), int(r["total"] or 0))
        for r in fifo_rows
    }
    today = date.today()
    out = []
    for r in rows:
        pid = r["ProductID"]
        stock = int(r["Stock"])
        avg = avg_map.get(pid, 0.0)
        expired_left, valid_left, purchased = fifo_map.get(pid, (0, 0, 0))
        # 无批次记录的库存（期初或调整）视为有效
        valid = min(stock, valid_left + max(0, stock - purchased))
        expired = stock - valid
        suggest = int(avg * 15)
        qty = max(0, suggest - valid)
        # 效期缺口占 60%，热销程度占 40%
        if suggest > 0:
            exp_score = round(100 * max(0.0, 1 - valid / suggest), 1)
            hot_score = round(exp_score * avg / max_avg, 1)
        else:
            exp_score = hot_score = 0.0
        weight = round(exp_score * 0.6 + hot_score * 0.4, 1)
        priority = "效期优先" if exp_score >= 50 else ("热销优先" if hot_score >= 25 else "常规")
        expire = r["LastExpire"]
        days = None
        soon = False
        if expire:
            try:
                days = (datetime.strptime(str(expire)[:10], "%Y-%m-%d").date() - today).days
                soon = 0 <= days <= 7
            except ValueError:
                pass
        out.append({
            "ProductID": pid, "ProductName": r["ProductName"],
            "CurrentStock": stock, "ValidStock": valid, "ExpiredStock": expired,
            "AvgDailySale": round(avg, 2), "SuggestStock": suggest,
            "SuggestOrderQty": qty,
            "EstimatedCost": round(qty * int(r["PurchasePriceCents"] or 0) / 100, 2),
            "ExpScore": exp_score, "HotScore": hot_score, "Weight": weight,
            "Priority": priority,
            "NearestExpireDate": str(expire)[:10] if expire else None,
            "DaysToExpire": days, "IsExpiringSoon": soon,
        })
    out.sort(key=lambda x: (-x["Weight"], -x["SuggestOrderQty"], x["ProductID"]))
    return out


@bp.route("/api/recommend/restock", methods=["GET"])
@login_ok
def recommend():
    return jsonify(restock_data())


