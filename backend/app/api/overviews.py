# -*- coding: utf-8 -*-
"""无 GeoServer 回退接口：六期真彩色概览 + 参考地类统计 + 行政边界 GeoJSON。

- GET /api/overviews            六期概览清单（year/url/extent/width/height）
- GET /api/overviews/boundary   38 区县边界 GeoJSON（EPSG:4326）
- GET /api/stats                参考地类六类统计（真实像元聚合，见 services/landcover.py）

产物由 analysis/05_export/export_overviews.py 生成；未生成时返回明确的缺口提示，绝不编造。
"""
import json
from pathlib import Path

from flask import Blueprint, current_app, jsonify, make_response, send_from_directory

from app.services import landcover

overviews_bp = Blueprint("overviews", __name__, url_prefix="/api")


def _static_dir() -> Path:
    return Path(current_app.static_folder)


def _url_to_static_path(url: str) -> Path:
    """把 /static/... 形式的 URL 转成 static 目录下的绝对路径。"""
    rel = url.lstrip("/")
    if rel.startswith("static/"):
        rel = rel[len("static/"):]
    return _static_dir() / rel


@overviews_bp.get("/overviews")
def list_overviews():
    """六期概览清单；未生成时返回空清单 + note（200，前端按缺口展示）。"""
    meta_path = _static_dir() / "overviews" / "overviews.json"
    if not meta_path.exists():
        return jsonify({
            "items": [],
            "note": "概览图未生成：请先运行 python analysis/05_export/export_overviews.py",
        })
    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return jsonify({"items": [], "note": "overviews.json 损坏，请重新生成概览"}), 500
    items = []
    for it in payload.get("items", []):
        png = _url_to_static_path(it["url"])
        if not png.exists():
            continue
        items.append({
            "year": it["year"],
            "url": it["url"],
            "width": it["width"],
            "height": it["height"],
            "top_left": it.get("top_left"),
            "resolution": it.get("resolution"),
            "extent4490": it.get("extent4490"),
            "extent3857": it.get("extent3857"),
        })
    return jsonify({
        "generated_at": payload.get("generated_at"),
        "crs": payload.get("crs"),
        "note": payload.get("note"),
        "items": items,
    })


@overviews_bp.get("/layers")
def list_layers():
    """全量清洗数据可视化图层目录（由 analysis/05_export/export_layers.py 生成）。"""
    meta_path = _static_dir() / "layers" / "catalog.json"
    if not meta_path.exists():
        return jsonify({
            "groups": [], "items": [],
            "note": "图层目录未生成：请运行 python analysis/05_export/export_layers.py",
        })
    try:
        payload = json.loads(meta_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return jsonify({"groups": [], "items": [], "note": "图层目录损坏，请重新生成"}), 500
    return jsonify(payload)


@overviews_bp.get("/overviews/boundary")
def boundary_geojson():
    """显示用行政边界（EPSG:4326，可视化级精度，供前端矢量叠加）。

    优先返回对齐版：项目市级外轮廓（与数据掩膜一致）+ 38 区县内部界线
    （DataV GCJ-02 已还原为 WGS84，裁剪至市级边界）。旧的 38 区县整面
    GeoJSON 保留为回退，避免图层缓存/旧调用直接 404。
    """
    geo_dir = _static_dir() / "geodata"
    for name in ("重庆市_38区县_显示边界.geojson", "重庆市_38区县.geojson"):
        if (geo_dir / name).exists():
            resp = make_response(send_from_directory(geo_dir, name, mimetype="application/geo+json"))
            # 边界修复后曾出现浏览器沿用旧缓存，仍显示旧 38 边界；明确禁止缓存。
            resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            resp.headers["Pragma"] = "no-cache"
            resp.headers["Expires"] = "0"
            return resp
    return jsonify({
        "error": "边界 GeoJSON 未生成",
        "detail": "请先运行 python analysis/05_export/export_overviews.py 或 build_aligned_boundary.py",
    }), 404


@overviews_bp.get("/stats")
def reference_stats():
    """参考地类六类统计（真实像元聚合）。"""
    stats = landcover.load_stats(compute_if_missing=True)
    if stats is None:
        return jsonify({
            "error": "参考地类统计不可用",
            "detail": "未找到统计缓存且 rasterio 不可用；请运行 "
                      "python analysis/05_export/export_overviews.py 生成",
        }), 503
    return jsonify(stats)
