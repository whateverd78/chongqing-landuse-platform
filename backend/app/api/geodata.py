# -*- coding: utf-8 -*-
"""地理数据接口：地理探测器结果 / 地图图层清单。"""
from flask import Blueprint, jsonify
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.extensions import db
from app.models import GeodetectorResult
from app.services import db_state, query
from app.services import raster

geodata_bp = Blueprint("geodata", __name__, url_prefix="/api/geodata")


@geodata_bp.get("/geodetector")
def geodetector():
    """地理探测器：单因子 q 值 + 交互探测（epoch 可选过滤）。"""
    epoch = query.optional_int("epoch")

    stmt = db.select(GeodetectorResult).order_by(
        GeodetectorResult.factor_a, GeodetectorResult.factor_b
    )
    if epoch is not None:
        stmt = stmt.where(GeodetectorResult.epoch == epoch)

    if not db_state.available():
        return jsonify({"factors": [], "interactions": [], "note": query.EMPTY_NOTE})
    try:
        rows = db.session.scalars(stmt).all()
        db_state.mark_up()
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return jsonify({"factors": [], "interactions": [], "note": query.EMPTY_NOTE})
    factors = []
    interactions = []
    for r in rows:
        if r.interaction:
            interactions.append({
                "factor_a": r.factor_a,
                "factor_b": r.factor_b,
                "q_value": r.q_value,
                "p_value": r.p_value,
                "interaction_type": r.interaction_type,
            })
        else:
            factors.append({
                "factor_a": r.factor_a,
                "q_value": r.q_value,
                "p_value": r.p_value,
            })

    if not factors and not interactions:
        return jsonify({"factors": [], "interactions": [], "note": query.EMPTY_NOTE})
    return jsonify({"factors": factors, "interactions": interactions})


@geodata_bp.get("/layers")
def layers():
    """GeoServer 图层清单（六期土地利用 WMS/WMTS）。"""
    return jsonify(raster.build_landuse_layers())
