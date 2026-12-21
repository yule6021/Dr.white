from flask import Blueprint, current_app, jsonify

from ..db import q_one

bp = Blueprint("misc", __name__)


@bp.route("/api/health", methods=["GET"])
def health():
    try:
        row = q_one("SELECT MAX(SaleTime) AS latest_sale FROM SalesOrders")
        return jsonify({
            "status": "success", "message": "ok", "database": "connected",
            "latest_sale_time": row["latest_sale"] if row else None,
        })
    except Exception:
        return jsonify({"status": "error", "message": "数据库连接失败"}), 503


@bp.route("/")
def index():
    return current_app.send_static_file("index.html")
