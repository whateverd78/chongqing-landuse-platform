# -*- coding: utf-8 -*-
"""字典接口：地类 / 时相 / 区县 / 因子 / 情景。

优先读数据库字典表（db/init.sql 已插入种子数据）；
字典表为空或数据库不可用（无 Docker 回退）时回退到
analysis/common/constants.py 的共享常量（口径一致，非伪造）。
"""
from flask import Blueprint, jsonify
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.extensions import db
from app.models import DictEpoch, DictFactor, DictLanduseClass, DictScenario, District
from app.services import db_state

# 共享常量（与 db/init.sql 字典种子数据一致）
from analysis.common import constants

meta_bp = Blueprint("meta", __name__, url_prefix="/api/meta")

# 因子单位兜底（与 db/init.sql 种子数据一致，仅用于字典表为空时）
_FACTOR_UNITS = {1: "m", 2: "°", 3: "m", 4: "m", 5: "人/km²", 6: "万元/km²", 7: "-"}


def _db_query_or_none(query_fn):
    """执行查询；数据库不可用 / 未初始化时返回 None（走常量回退），绝不崩溃。"""
    if not db_state.available():
        return None
    try:
        rows = query_fn()
        db_state.mark_up()
        return rows
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return None


@meta_bp.get("/classes")
def list_classes():
    """六类地类：[{code,name,color}]。"""
    rows = _db_query_or_none(
        lambda: db.session.scalars(
            db.select(DictLanduseClass).order_by(DictLanduseClass.code)
        ).all()
    )
    if rows:
        return jsonify([
            {"code": r.code, "name": r.name, "color": r.color} for r in rows
        ])
    return jsonify([
        {"code": code, "name": name, "color": color}
        for code, (name, color) in constants.LANDUSE_CLASSES.items()
    ])


@meta_bp.get("/epochs")
def list_epochs():
    """六时相：[2000,2005,2010,2015,2020,2025]。"""
    rows = _db_query_or_none(
        lambda: db.session.scalars(
            db.select(DictEpoch.year).order_by(DictEpoch.year)
        ).all()
    )
    if rows:
        return jsonify([int(r) for r in rows])
    return jsonify(constants.EPOCHS)


@meta_bp.get("/districts")
def list_districts():
    """38 区县：[{code,name,region_group}]。"""
    rows = _db_query_or_none(
        lambda: db.session.scalars(
            db.select(District).order_by(District.code)
        ).all()
    )
    if rows:
        return jsonify([
            {"code": r.code, "name": r.name, "region_group": r.region_group}
            for r in rows
        ])
    return jsonify([
        {"code": code, "name": name, "region_group": group}
        for code, (name, group) in constants.DISTRICTS.items()
    ])


@meta_bp.get("/factors")
def list_factors():
    """七因子：[{id,name,unit}]。"""
    rows = _db_query_or_none(
        lambda: db.session.scalars(
            db.select(DictFactor).order_by(DictFactor.id)
        ).all()
    )
    if rows:
        return jsonify([
            {"id": r.id, "name": r.name, "unit": r.unit} for r in rows
        ])
    return jsonify([
        {"id": fid, "name": name, "unit": _FACTOR_UNITS.get(fid)}
        for fid, name in constants.FACTORS.items()
    ])


@meta_bp.get("/scenarios")
def list_scenarios():
    """三情景：[{id,code,name}]。"""
    rows = _db_query_or_none(
        lambda: db.session.scalars(
            db.select(DictScenario).order_by(DictScenario.id)
        ).all()
    )
    if rows:
        return jsonify([
            {"id": r.id, "code": r.code, "name": r.name} for r in rows
        ])
    return jsonify([
        {"id": sid, "code": code, "name": name}
        for sid, (code, name) in constants.SCENARIOS.items()
    ])
