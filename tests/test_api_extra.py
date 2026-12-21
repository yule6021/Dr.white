import hashlib
import sqlite3

from werkzeug.security import generate_password_hash

import app
from conftest import auth, login


def test_batches_include_summary_and_expiry_status(client, admin_token):
    resp = client.get("/api/products/1/batches", headers=auth(admin_token))
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["product"]["ProductID"] == 1
    assert data["summary"]["batch_count"] > 0
    assert data["summary"]["total_purchase_qty"] > 0
    assert isinstance(data["summary"]["total_purchase_amount"], float)
    assert data["batches"]
    for batch in data["batches"]:
        assert batch["Status"] in ("normal", "expiring", "expired", "unknown")
        if batch["Status"] != "unknown":
            assert isinstance(batch["DaysToExpire"], int)
    assert client.get("/api/products/999999/batches", headers=auth(admin_token)).status_code == 404


def test_operator_stats_and_categories(client, admin_token):
    rows = client.get(
        "/api/stats/operator-stat?start=2000-01-01&end=2099-12-31",
        headers=auth(admin_token),
    ).get_json()
    assert {row["Username"] for row in rows} >= {"admin", "cashier"}
    for row in rows:
        assert {"SaleCount", "SaleTotal", "RefundCount", "RefundTotal"} <= set(row)
        assert row["SaleCount"] >= 0 and row["RefundCount"] >= 0
        assert isinstance(row["SaleTotal"], float)
        assert isinstance(row["RefundTotal"], float)

    categories = client.get("/api/categories", headers=auth(admin_token)).get_json()
    assert len(categories) >= 15
    assert len(categories) == len(set(categories))


def test_export_rows_and_sale_items(client, admin_token):
    health = client.get("/api/health").get_json()
    day = health["latest_sale_time"][:10]
    rows = client.get(
        f"/api/export/preview-sales?start={day}&end={day}",
        headers=auth(admin_token),
    ).get_json()
    assert rows
    assert len(rows) <= 30000
    for row in rows:
        assert {"SaleID", "TotalAmount", "UnitPrice", "SubTotal", "ProductName"} <= set(row)
        assert row["TotalAmount"] >= 0
        assert row["UnitPrice"] >= 0

    order = client.get("/api/sales/orders?limit=1", headers=auth(admin_token)).get_json()[0]
    detail = client.get(f"/api/sales/{order['SaleID']}/items", headers=auth(admin_token)).get_json()
    assert detail["order"]["SaleID"] == order["SaleID"]
    assert detail["items"]
    assert round(sum(item["SubTotal"] for item in detail["items"]), 2) == round(order["TotalAmount"], 2)
    for item in detail["items"]:
        assert 0 <= item["RefundedQty"] <= item["Quantity"]
    assert client.get("/api/sales/999999/items", headers=auth(admin_token)).status_code == 404


def test_stock_adjust_and_audit_formula(client, admin_token, cashier_token):
    product = client.post(
        "/api/products",
        json={
            "ProductName": "库存调整测试商品",
            "Category": "测试",
            "PurchasePrice": 1,
            "SalePrice": 2,
            "Stock": 2,
        },
        headers=auth(admin_token),
    ).get_json()["product"]
    pid = product["ProductID"]

    assert client.post(
        "/api/stock-adjust",
        json={"ProductID": pid, "Quantity": 3, "Reason": "盘点盘盈"},
        headers=auth(admin_token),
    ).get_json()["report"]["AfterStock"] == 5
    assert client.post(
        "/api/stock-adjust",
        json={"ProductID": pid, "Quantity": -2, "Reason": "盘点盘亏"},
        headers=auth(admin_token),
    ).get_json()["report"]["AfterStock"] == 3
    assert client.post(
        "/api/stock-adjust",
        json={"ProductID": pid, "Quantity": 0, "Reason": "无效"},
        headers=auth(admin_token),
    ).status_code == 400
    assert client.post(
        "/api/stock-adjust",
        json={"ProductID": pid, "Quantity": -100, "Reason": "过量盘亏"},
        headers=auth(admin_token),
    ).status_code == 400
    assert client.post(
        "/api/stock-adjust",
        json={"ProductID": pid, "Quantity": 1, "Reason": "越权"},
        headers=auth(cashier_token),
    ).status_code == 403

    audit = next(
        row for row in client.get("/api/stats/purchase-vs-sale", headers=auth(admin_token)).get_json()
        if row["ProductID"] == pid
    )
    assert audit["CurrentStock"] == 3
    assert audit["AdjustQty"] == 3


def test_all_products_satisfy_audit_formula(client, admin_token):
    rows = client.get("/api/stats/purchase-vs-sale", headers=auth(admin_token)).get_json()
    assert len(rows) >= 246
    for row in rows:
        expected = (
            row["InitialStock"] + row["TotalPurchaseQty"] - row["TotalSaleQty"]
            + row["RefundQty"] + row["AdjustQty"]
        )
        assert row["CurrentStock"] == expected, row["ProductID"]


def test_restock_recommendation_is_sorted_and_non_negative(client, admin_token):
    rows = client.get("/api/recommend/restock", headers=auth(admin_token)).get_json()
    assert rows
    weights = [row["Weight"] for row in rows]
    assert weights == sorted(weights, reverse=True)
    for row in rows:
        assert row["SuggestOrderQty"] >= 0
        assert row["EstimatedCost"] >= 0
        assert row["ValidStock"] >= 0
        assert row["ExpiredStock"] >= 0
        assert row["Priority"] in ("效期优先", "热销优先", "常规")


def test_refund_reason_catalog(client, admin_token):
    data = client.get("/api/refund-reasons", headers=auth(admin_token)).get_json()
    assert len(data["groups"]) == 3
    tags = [tag["tag"] for group in data["groups"] for tag in group["tags"]]
    assert len(tags) == 6
    assert len(tags) == len(set(tags))
    assert data["custom_category"] == "其他"


def test_expired_session_is_rejected(client):
    import sqlite3

    conn = sqlite3.connect(app.DB_PATH)
    conn.execute(
        "INSERT INTO Users (Username, Password, Role) VALUES (?, ?, ?)",
        ("ttltest", generate_password_hash("TtlTest@123", method="pbkdf2:sha256"), "收银员"),
    )
    conn.commit()
    conn.close()

    token = login(client, "ttltest", "TtlTest@123").get_json()["token"]
    conn = sqlite3.connect(app.DB_PATH)
    conn.execute(
        "UPDATE Sessions SET ExpiresAt = '2000-01-01 00:00:00' WHERE TokenHash = ?",
        (hashlib.sha256(token.encode()).hexdigest(),),
    )
    conn.commit()
    conn.close()

    assert client.get("/api/products", headers=auth(token)).status_code == 401
