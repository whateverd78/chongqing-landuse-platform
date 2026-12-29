# -*- coding: utf-8 -*-
"""Flask 应用工厂：注册蓝图、CORS、健康检查与数据库异常处理。"""
from flask import Flask, jsonify, request
from flask_cors import CORS
from sqlalchemy.exc import OperationalError, ProgrammingError

from config import Config
from app.extensions import db


def create_app(config_class=Config):
    """创建并配置 Flask 应用实例。"""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # 中文 JSON 直接输出，避免 \uXXXX 转义
    app.json.ensure_ascii = False

    db.init_app(app)

    # 启动时探测一次数据库：无 PostGIS 时预先熔断，首个页面请求不再逐接口等待 2s
    from app.services import db_state
    try:
        with app.app_context():
            db.session.execute(db.text("SELECT 1 FROM landuse_stat LIMIT 1"))
        db_state.mark_up()
    except Exception:  # noqa: BLE001 —— 数据库未启动/未建表均按不可用处理
        db_state.mark_down(60)

    # 跨域：允许前端 Vite 开发服务器（5173）等来源访问
    CORS(app)

    # ---- 注册蓝图 ----
    from app.api import admin, district, geodata, landuse, meta, overviews, simulation, stats

    app.register_blueprint(meta.meta_bp)
    app.register_blueprint(landuse.landuse_bp)
    app.register_blueprint(stats.stats_bp)
    app.register_blueprint(simulation.simulation_bp)
    app.register_blueprint(geodata.geodata_bp)
    app.register_blueprint(admin.admin_bp)
    # 无 GeoServer/无 PostGIS 回退：概览清单 / 参考地类统计 / 边界
    app.register_blueprint(overviews.overviews_bp)
    app.register_blueprint(district.district_bp)

    # 3D 地形元数据/界线/标签更新后避免浏览器复用旧 JSON；页面仍需重新加载才会重建场景。
    @app.after_request
    def _terrain3d_no_cache(response):
        if (request.path.startswith("/static/terrain3d/") and request.path.endswith((".json", ".bin"))) or request.path == "/static/samples/review.html":
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    # ---- 健康检查（含数据状态盘点）----
    @app.route("/api/health")
    def health():
        from app.services import datastatus

        return jsonify({
            "status": "ok",
            "app": "chongqing-landuse-backend",
            "database": _db_status(),
            "geoserver": {"configured_url": app.config["GEOSERVER_URL"]},
            "data": datastatus.build_data_status(),
        })

    # ---- 数据库异常处理（不崩溃，返回 503 与明确提示）----
    @app.errorhandler(OperationalError)
    def handle_operational_error(e):
        _rollback_quietly()
        return (
            jsonify({
                "error": "数据库连接失败",
                "detail": _safe_detail(e),
                "note": "请确认 PostGIS 服务已启动：docker compose up -d",
            }),
            503,
        )

    @app.errorhandler(ProgrammingError)
    def handle_programming_error(e):
        _rollback_quietly()
        return (
            jsonify({
                "error": "数据库未初始化",
                "detail": _safe_detail(e),
                "note": "请先执行 db/init.sql 建表并导入字典种子数据",
            }),
            503,
        )

    return app


def _db_status() -> str:
    """数据库探活（连接被拒时即时返回，不拖垮 health）。"""
    from app.services import db_state

    if not db_state.available():
        return "unavailable (cached)"
    try:
        db.session.execute(db.text("SELECT 1"))
        db_state.mark_up()
        return "ok"
    except Exception as exc:  # noqa: BLE001 —— 任何连接异常都如实报告
        db_state.mark_down()
        return f"unavailable ({type(exc).__name__})"


def _rollback_quietly():
    """尽力回滚会话，避免连接失败时残留坏事务。"""
    try:
        db.session.rollback()
    except Exception:  # noqa: BLE001 —— 回滚失败不影响主流程
        pass


def _safe_detail(exc):
    """截断异常原文，避免把连接串等敏感信息泄漏到响应里。"""
    text = str(exc)
    return text[:300] if text else "unknown"
