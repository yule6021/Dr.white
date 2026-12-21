import threading

from werkzeug.security import generate_password_hash

import app
from conftest import auth, login


def test_health_and_security_headers(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json()["database"] == "connected"

    page = client.get("/")
    assert page.status_code == 200
    assert page.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]
    assert page.headers["X-Content-Type-Options"] == "nosniff"


def test_login_and_rate_limit(client):
    assert login(client, "admin", "Admin@123").status_code == 200
    assert login(client, "admin", "wrong").status_code == 401

    for _ in range(app.LOGIN_MAX_FAILURES):
        assert login(client, "nobody", "wrong").status_code == 401
    blocked = login(client, "nobody", "wrong")
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0


def test_list_endpoints_are_paginated(client, admin_token):
    resp = client.get("/api/sales", headers=auth(admin_token))
    data = resp.get_json()
    assert isinstance(data, dict)
    assert data["page"] == 1
    assert len(data["items"]) <= 50

    for path in ("/api/purchase", "/api/refunds"):
        data = client.get(path, headers=auth(admin_token)).get_json()
        assert isinstance(data, dict) and data["page"] == 1 and len(data["items"]) <= 50


def test_cashier_cannot_purchase(client, cashier_token):
    resp = client.post(
        "/api/purchase",
        json={"Supplier": "x", "Items": []},
        headers=auth(cashier_token),
    )
    assert resp.status_code == 403


def test_product_create_edit_and_opening_adjustment(client, admin_token):
    created = client.post(
        "/api/products",
        json={
            "ProductName": "接口测试商品",
            "Category": "测试",
            "PurchasePrice": 1,
            "SalePrice": 2,
            "Stock": 4,
        },
        headers=auth(admin_token),
    )
    assert created.status_code == 200
    product = created.get_json()["product"]
    pid = product["ProductID"]
    assert product["InitialStock"] == 0

    audit = next(
        row for row in client.get("/api/stats/purchase-vs-sale", headers=auth(admin_token)).get_json()
        if row["ProductID"] == pid
    )
    assert (audit["InitialStock"], audit["AdjustQty"], audit["CurrentStock"]) == (0, 4, 4)

    edited = client.put(
        f"/api/products/{pid}",
        json={
            "ProductName": "接口测试商品-改",
            "Category": "测试",
            "PurchasePrice": 1.5,
            "SalePrice": 2.5,
            "Unit": "箱",
        },
        headers=auth(admin_token),
    )
    assert edited.status_code == 200
    products = client.get("/api/products", headers=auth(admin_token)).get_json()
    updated = next(p for p in products if p["ProductID"] == pid)
    assert (updated["ProductName"], updated["SalePrice"], updated["Unit"]) == ("接口测试商品-改", 2.5, "箱")


def test_purchase_updates_reference_price_and_allows_loss_sale(client, admin_token, cashier_token):
    product = client.post(
        "/api/products",
        json={
            "ProductName": "进货价测试商品",
            "Category": "测试",
            "PurchasePrice": 1,
            "SalePrice": 2,
            "Stock": 0,
        },
        headers=auth(admin_token),
    ).get_json()["product"]
    pid = product["ProductID"]

    purchased = client.post(
        "/api/purchase",
        json={
            "Supplier": "测试供应商",
            "Items": [
                {"ProductID": pid, "Quantity": 1, "UnitPrice": 3,
                 "ProduceDate": "2026-12-01", "ShelfLifeDays": 30}
            ],
        },
        headers=auth(admin_token),
    )
    assert purchased.status_code == 200

    updated = next(
        p for p in client.get("/api/products", headers=auth(admin_token)).get_json()
        if p["ProductID"] == pid
    )
    assert updated["PurchasePrice"] == 3
    assert updated["Stock"] == 1

    sold = client.post(
        "/api/sale",
        json={"Items": [{"ProductID": pid, "Quantity": 1}]},
        headers=auth(cashier_token),
    )
    assert sold.status_code == 200
    assert sold.get_json()["report"]["TotalAmount"] == 2


def test_sale_and_refund_roundtrip(client, admin_token, cashier_token):
    product = next(
        p for p in client.get("/api/products", headers=auth(admin_token)).get_json()
        if p["Stock"] >= 2
    )
    before = product["Stock"]
    sold = client.post(
        "/api/sale",
        json={"Items": [{"ProductID": product["ProductID"], "Quantity": 2}]},
        headers=auth(cashier_token),
    )
    assert sold.status_code == 200
    report = sold.get_json()["report"]
    assert report["TotalAmount"] == round(product["SalePrice"] * 2, 2)

    refund = client.post(
        "/api/refund",
        json={
            "SaleID": report["SaleID"],
            "ProductID": product["ProductID"],
            "Quantity": 1,
            "ReasonTag": "质量问题",
        },
        headers=auth(admin_token),
    )
    assert refund.status_code == 200
    assert refund.get_json()["report"]["RefundAmount"] == product["SalePrice"]

    too_many = client.post(
        "/api/refund",
        json={
            "SaleID": report["SaleID"],
            "ProductID": product["ProductID"],
            "Quantity": 5,
            "ReasonTag": "质量问题",
        },
        headers=auth(admin_token),
    )
    assert too_many.status_code == 400

    after = next(
        p for p in client.get("/api/products", headers=auth(admin_token)).get_json()
        if p["ProductID"] == product["ProductID"]
    )["Stock"]
    # 质量问题退款自动报损，库存净变化为 -2
    assert after == before - 2


def test_change_password_invalidates_other_sessions(client):
    import sqlite3

    conn = sqlite3.connect(app.DB_PATH)
    conn.execute(
        "INSERT INTO Users (Username, Password, Role) VALUES (?, ?, ?)",
        ("pwdtest", generate_password_hash("PwdTest@123", method="pbkdf2:sha256"), "收银员"),
    )
    conn.commit()
    conn.close()

    token_a = login(client, "pwdtest", "PwdTest@123").get_json()["token"]
    token_b = login(client, "pwdtest", "PwdTest@123").get_json()["token"]

    changed = client.post(
        "/api/password",
        json={"OldPassword": "PwdTest@123", "NewPassword": "PwdTest@456"},
        headers=auth(token_a),
    )
    assert changed.status_code == 200
    assert client.get("/api/products", headers=auth(token_b)).status_code == 401
    assert client.get("/api/products", headers=auth(token_a)).status_code == 200
    assert login(client, "pwdtest", "PwdTest@123").status_code == 401
    assert login(client, "pwdtest", "PwdTest@456").status_code == 200


def test_concurrent_sales_do_not_oversell(client, admin_token):
    created = client.post(
        "/api/products",
        json={
            "ProductName": "并发测试商品",
            "Category": "测试",
            "PurchasePrice": 1,
            "SalePrice": 2,
            "Stock": 4,
        },
        headers=auth(admin_token),
    ).get_json()["product"]
    pid = created["ProductID"]

    results = []
    lock = threading.Lock()

    def buy():
        thread_client = app.app.test_client()
        resp = thread_client.post(
            "/api/sale",
            json={"Items": [{"ProductID": pid, "Quantity": 1}]},
            headers=auth(admin_token),
        )
        with lock:
            results.append(resp.status_code)

    threads = [threading.Thread(target=buy) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    stock = next(
        p["Stock"] for p in client.get("/api/products", headers=auth(admin_token)).get_json()
        if p["ProductID"] == pid
    )
    assert results.count(200) == 4
    assert results.count(400) == 4
    assert stock == 0
