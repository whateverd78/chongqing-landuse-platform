# -*- coding: utf-8 -*-
"""后台数据管理接口：数据源 / 栅格资产 / 分类样本。

这里做的是元数据的增删改查（非统计数值），空表返回空列表即可；
数据库不可用时异常由 app 工厂的错误处理器转成 503。
"""
import json
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.extensions import db
from app.models import DataSource, RasterAsset, SamplePoint
from app.services import db_state, query


def _local_json(name: str):
    """无数据库时读取本地快照（静态目录），避免后台模块空白。"""
    p = Path(current_app.static_folder or "") / "admin" / name
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _local_samples():
    p = Path(current_app.static_folder or "") / "samples" / "reference_samples.json"
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")

# 允许通过请求体写入的字段（白名单，防止越权写 id/created_at 等）
_DATASOURCE_FIELDS = [
    "name", "category", "source_url", "license", "resolution",
    "time_range", "coordinate", "downloaded", "local_path", "note",
]
_RASTER_FIELDS = [
    "name", "category", "epoch", "class_scheme", "file_path",
    "bbox", "srid", "resolution", "nodata",
]


# ---------------------------------------------------------------------------
# 数据源
# ---------------------------------------------------------------------------

@admin_bp.get("/data-sources")
def list_data_sources():
    """列出全部数据源元数据（无数据库时读取本地快照）。"""
    if not db_state.available():
        return jsonify(_local_json("data_sources.json") or [])
    try:
        rows = db.session.scalars(db.select(DataSource).order_by(DataSource.id)).all()
        db_state.mark_up()
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return jsonify(_local_json("data_sources.json") or [])
    if not rows:
        return jsonify(_local_json("data_sources.json") or [])
    return jsonify([_datasource_to_dict(r) for r in rows])


@admin_bp.post("/data-sources")
def create_data_source():
    """新建数据源。"""
    payload = request.get_json(silent=True) or {}
    if not (payload.get("name") or "").strip():
        return jsonify({"error": "字段 name 必填"}), 400
    row = DataSource(**{k: payload.get(k) for k in _DATASOURCE_FIELDS if k in payload})
    db.session.add(row)
    db.session.commit()
    return jsonify(_datasource_to_dict(row)), 201


@admin_bp.put("/data-sources/<int:pk>")
def update_data_source(pk):
    """更新数据源。"""
    row = db.get_or_404(DataSource, pk)
    payload = request.get_json(silent=True) or {}
    for k in _DATASOURCE_FIELDS:
        if k in payload:
            setattr(row, k, payload[k])
    db.session.commit()
    return jsonify(_datasource_to_dict(row))


@admin_bp.delete("/data-sources/<int:pk>")
def delete_data_source(pk):
    """删除数据源。"""
    row = db.get_or_404(DataSource, pk)
    db.session.delete(row)
    db.session.commit()
    return jsonify({"deleted": pk})


def _datasource_to_dict(r):
    return {
        "id": r.id,
        "name": r.name,
        "category": r.category,
        "source_url": r.source_url,
        "license": r.license,
        "resolution": r.resolution,
        "time_range": r.time_range,
        "coordinate": r.coordinate,
        "downloaded": r.downloaded,
        "local_path": r.local_path,
        "note": r.note,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


# ---------------------------------------------------------------------------
# 栅格资产
# ---------------------------------------------------------------------------

@admin_bp.get("/raster-assets")
def list_raster_assets():
    """列出全部栅格资产登记（无数据库时读取本地快照）。"""
    if not db_state.available():
        return jsonify(_local_json("raster_assets.json") or [])
    try:
        rows = db.session.scalars(db.select(RasterAsset).order_by(RasterAsset.id)).all()
        db_state.mark_up()
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return jsonify(_local_json("raster_assets.json") or [])
    if not rows:
        return jsonify(_local_json("raster_assets.json") or [])
    return jsonify([_raster_to_dict(r) for r in rows])


@admin_bp.post("/raster-assets")
def create_raster_asset():
    """新建栅格资产登记。"""
    payload = request.get_json(silent=True) or {}
    if not (payload.get("name") or "").strip():
        return jsonify({"error": "字段 name 必填"}), 400
    row = RasterAsset(**{k: payload.get(k) for k in _RASTER_FIELDS if k in payload})
    db.session.add(row)
    db.session.commit()
    return jsonify(_raster_to_dict(row)), 201


@admin_bp.put("/raster-assets/<int:pk>")
def update_raster_asset(pk):
    """更新栅格资产登记。"""
    row = db.get_or_404(RasterAsset, pk)
    payload = request.get_json(silent=True) or {}
    for k in _RASTER_FIELDS:
        if k in payload:
            setattr(row, k, payload[k])
    db.session.commit()
    return jsonify(_raster_to_dict(row))


@admin_bp.delete("/raster-assets/<int:pk>")
def delete_raster_asset(pk):
    """删除栅格资产登记。"""
    row = db.get_or_404(RasterAsset, pk)
    db.session.delete(row)
    db.session.commit()
    return jsonify({"deleted": pk})


def _raster_to_dict(r):
    return {
        "id": r.id,
        "name": r.name,
        "category": r.category,
        "epoch": r.epoch,
        "class_scheme": r.class_scheme,
        "file_path": r.file_path,
        "bbox": r.bbox,
        "srid": r.srid,
        "resolution": r.resolution,
        "nodata": r.nodata,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


# ---------------------------------------------------------------------------
# 分类样本
# ---------------------------------------------------------------------------

@admin_bp.get("/samples")
def list_samples():
    """分页列出分类样本（几何以 GeoJSON 返回）。"""
    page = max(1, query.optional_int("page", default=1) or 1)
    page_size = min(max(1, query.optional_int("page_size", default=20) or 20), 200)

    total = 0
    rows = []
    if db_state.available():
        try:
            total = db.session.scalar(db.select(db.func.count()).select_from(SamplePoint)) or 0
            rows = db.session.execute(
                db.select(
                    SamplePoint.id,
                    SamplePoint.epoch,
                    SamplePoint.class_,
                    SamplePoint.split,
                    SamplePoint.source,
                    db.func.ST_AsGeoJSON(SamplePoint.geom).label("geojson"),
                )
                .order_by(SamplePoint.id)
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            db_state.mark_up()
        except (OperationalError, ProgrammingError):
            db_state.mark_down()
            total, rows = 0, []

    if total == 0:
        # 无数据库/空表回退：使用由 CLCD 2025 生成的真实参考样本库（来源字段已标注）
        all_samples = _local_samples()
        total = len(all_samples)
        start = (page - 1) * page_size
        page_rows = all_samples[start:start + page_size]
        return jsonify({
            "total": total,
            "page": page,
            "page_size": page_size,
            "data": [
                {
                    "id": i + start + 1,
                    "epoch": s.get("epoch"),
                    "class": s.get("class"),
                    "name": s.get("name"),
                    "split": s.get("split"),
                    "source": s.get("source"),
                    "geometry": {"type": "Point", "coordinates": [s.get("lng"), s.get("lat")]},
                }
                for i, s in enumerate(page_rows)
            ],
        })

    data = []
    for r in rows:
        data.append({
            "id": r.id,
            "epoch": r.epoch,
            "class": r.class_,
            "split": r.split,
            "source": r.source,
            "geometry": json.loads(r.geojson) if r.geojson else None,
        })

    return jsonify({
        "total": total,
        "page": page,
        "page_size": page_size,
        "data": data,
    })


@admin_bp.post("/samples/import")
def import_samples():
    """导入分类样本。

    请求体二选一：
    1) {"samples": [{"epoch":..,"class":..,"split":..,"source":..,"geometry":{...}}]}
    2) GeoJSON FeatureCollection：{"type":"FeatureCollection","features":[...]}
    几何统一以 CGCS2000（EPSG:4490）入库。
    """
    payload = request.get_json(silent=True) or {}
    samples = payload.get("samples")
    features = payload.get("features")

    records = []
    if isinstance(samples, list):
        records = [_normalize_sample(s) for s in samples]
    elif isinstance(features, list):
        for f in features:
            props = f.get("properties") or {}
            records.append({
                "epoch": props.get("epoch"),
                "class": props.get("class"),
                "split": props.get("split"),
                "source": props.get("source"),
                "geometry": f.get("geometry"),
            })
    else:
        return jsonify({
            "error": "请求体需为 {\"samples\":[...]} 或 GeoJSON FeatureCollection"
        }), 400

    if not records:
        return jsonify({"error": "没有可导入的样本"}), 400

    inserted = 0
    for rec in records:
        geom = rec.get("geometry")
        if not geom:
            continue
        db.session.execute(
            db.text(
                "INSERT INTO sample_point (epoch, class, split, source, geom) "
                "VALUES (:epoch, :class, :split, :source, "
                "ST_SetSRID(ST_GeomFromGeoJSON(:geojson), 4490))"
            ),
            {
                "epoch": rec.get("epoch"),
                "class": rec.get("class"),
                "split": rec.get("split"),
                "source": rec.get("source"),
                "geojson": json.dumps(geom),
            },
        )
        inserted += 1
    db.session.commit()
    return jsonify({"imported": inserted}), 201


def _normalize_sample(item):
    """把简易样本条目规范化为统一结构。"""
    if not isinstance(item, dict):
        return {}
    return {
        "epoch": item.get("epoch"),
        "class": item.get("class"),
        "split": item.get("split"),
        "source": item.get("source"),
        "geometry": item.get("geometry"),
    }
