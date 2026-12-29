# -*- coding: utf-8 -*-
"""一张图 + 变化监测接口：转移矩阵 / 动态度 / 冷热点（GeoJSON）。

所有数值均来自数据库真实记录；表为空时返回空数据兜底（绝不伪造）。
"""
import json

from flask import Blueprint, jsonify
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.extensions import db
from app.models import DynamicDegree, HotspotResult, LanduseTransfer
from app.services import db_state, query

landuse_bp = Blueprint("landuse", __name__, url_prefix="/api/landuse")


@landuse_bp.get("/transfer")
def landuse_transfer():
    """转移矩阵：from_epoch → to_epoch，地类→地类面积。"""
    from_epoch = query.optional_int("from_epoch")
    to_epoch = query.optional_int("to_epoch")

    stmt = db.select(LanduseTransfer).order_by(
        LanduseTransfer.from_class, LanduseTransfer.to_class
    )
    if from_epoch is not None:
        stmt = stmt.where(LanduseTransfer.from_epoch == from_epoch)
    if to_epoch is not None:
        stmt = stmt.where(LanduseTransfer.to_epoch == to_epoch)

    if not db_state.available():
        return jsonify(query.empty_data())
    try:
        rows = db.session.scalars(stmt).all()
        db_state.mark_up()
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return jsonify(query.empty_data())
    return jsonify(query.serialize_or_fallback(rows, _transfer_to_dict))


def _transfer_to_dict(r):
    return {
        "from_epoch": r.from_epoch,
        "to_epoch": r.to_epoch,
        "from_class": r.from_class,
        "to_class": r.to_class,
        "area_km2": r.area_km2,
    }


@landuse_bp.get("/dynamic")
def landuse_dynamic():
    """动态度：区县尺度 K 值与综合动态度 LC（district 省略=全市）。"""
    stmt = (
        db.select(DynamicDegree)
        .order_by(DynamicDegree.from_epoch, DynamicDegree.to_epoch, DynamicDegree.class_)
        .where(query.district_filter(DynamicDegree.district))
    )
    if not db_state.available():
        return jsonify(query.empty_data())
    try:
        rows = db.session.scalars(stmt).all()
        db_state.mark_up()
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return jsonify(query.empty_data())
    return jsonify(query.serialize_or_fallback(rows, _dynamic_to_dict))


def _dynamic_to_dict(r):
    return {
        "from_epoch": r.from_epoch,
        "to_epoch": r.to_epoch,
        "class": r.class_,
        "k_value": r.k_value,
    }


@landuse_bp.get("/hotspot")
def landuse_hotspot():
    """冷热点 GeoJSON FeatureCollection（epoch / class 可选过滤）。"""
    epoch = query.optional_int("epoch")
    class_code = query.optional_int("class")

    stmt = db.select(
        HotspotResult.epoch,
        HotspotResult.class_,
        HotspotResult.method,
        HotspotResult.bin,
        db.func.ST_AsGeoJSON(HotspotResult.geom).label("geojson"),
    )
    if epoch is not None:
        stmt = stmt.where(HotspotResult.epoch == epoch)
    if class_code is not None:
        stmt = stmt.where(HotspotResult.class_ == class_code)

    if not db_state.available():
        return jsonify({"type": "FeatureCollection", "features": [], "note": query.EMPTY_NOTE})
    try:
        rows = db.session.execute(stmt).all()
        db_state.mark_up()
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return jsonify({"type": "FeatureCollection", "features": [], "note": query.EMPTY_NOTE})
    features = []
    for r in rows:
        if not r.geojson:
            continue
        features.append({
            "type": "Feature",
            "properties": {
                "epoch": r.epoch,
                "class": r.class_,
                "method": r.method,
                "bin": r.bin,
            },
            "geometry": json.loads(r.geojson),
        })

    if not features:
        return jsonify({
            "type": "FeatureCollection",
            "features": [],
            "note": query.EMPTY_NOTE,
        })
    return jsonify({"type": "FeatureCollection", "features": features})
