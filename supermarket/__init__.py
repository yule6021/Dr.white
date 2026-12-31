import sqlite3

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import DEMO_AUTO_DATA, STATIC_DIR, TRUST_PROXY
from .errors import ApiError
from .routes import register_blueprints


def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval'; connect-src 'self'; font-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    )
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    if request.is_secure:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return resp


def create_app():
    app = Flask(
        __name__,
        static_folder=STATIC_DIR,
        static_url_path="/static",
    )
    if TRUST_PROXY:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    register_blueprints(app)
    app.after_request(security_headers)

    @app.errorhandler(ApiError)
    def on_api_error(e):
        return jsonify({"status": "error", "message": e.message}), e.code

    @app.errorhandler(sqlite3.IntegrityError)
    def on_integrity_error(e):
        app.logger.warning("数据库约束校验失败：%s", e)
        return jsonify({"status": "error", "message": "数据校验失败，库存或金额不满足约束，请刷新后重试"}), 400

    @app.errorhandler(sqlite3.OperationalError)
    def on_operational_error(e):
        app.logger.warning("数据库繁忙或不可用：%s", e)
        resp = jsonify({"status": "error", "message": "数据库繁忙或不可用，请稍后重试"})
        resp.status_code = 503
        resp.headers["Retry-After"] = "3"
        return resp

    @app.errorhandler(Exception)
    def on_error(e):
        if isinstance(e, HTTPException):
            return jsonify({"status": "error", "message": e.description}), e.code
        app.logger.exception(e)
        return jsonify({"status": "error", "message": "服务器内部错误，请稍后重试"}), 500

    if DEMO_AUTO_DATA:
        from . import demo

        try:
            demo.ensure_demo_data()
        except Exception:
            app.logger.exception("启动时自动生成演示数据失败")
        demo.start_daily_refresh()

    return app
