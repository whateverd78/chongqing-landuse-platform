# -*- coding: utf-8 -*-
"""专题统计接口：六类面积占比 / 景观格局指数。

所有数值均来自数据库真实记录；表为空或数据库不可用时：
- /stat 回退到「参考地类统计」（GlobeLand30/CLCD 真实像元聚合，仅全市口径）；
- 其余接口返回空数据兜底（绝不伪造）。
"""
from flask import Blueprint, jsonify, request
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.extensions import db
from app.models import LandscapeMetric, LanduseStat
from app.services import db_state, landcover, query

# 共享常量：地类编码 → 名称
from analysis.common import constants

stats_bp = Blueprint("stats", __name__, url_prefix="/api/landuse")


@stats_bp.get("/stat")
def landuse_stat():
    """六类面积与占比（district 省略=全市）。"""
    epoch = query.optional_int("epoch")
    district = query.optional_int("district")

    stmt = db.select(LanduseStat).order_by(LanduseStat.class_)
    if epoch is not None:
        stmt = stmt.where(LanduseStat.epoch == epoch)
    stmt = stmt.where(query.district_filter(LanduseStat.district))

    rows = None
    if db_state.available():
        try:
            rows = db.session.scalars(stmt).all()
            db_state.mark_up()
        except (OperationalError, ProgrammingError):
            db_state.mark_down()
            rows = None

    if rows:
        return jsonify([_stat_to_dict(r) for r in rows])

    # 空表 / 数据库不可用：全市口径回退到参考地类真实统计
    if district is None:
        fallback = landcover.epoch_stats_or_none(epoch)
        if fallback is not None:
            return jsonify(fallback)

    return jsonify(query.empty_data())


def _stat_to_dict(r):
    return {
        "class": r.class_,
        "name": constants.CLASS_NAMES.get(r.class_, str(r.class_)),
        "area_km2": r.area_km2,
        "ratio": r.ratio,
        "patch_count": r.patch_count,
    }


@stats_bp.get("/landscape")
def landuse_landscape():
    """景观格局指数：epoch / district / class / metric 均可选过滤。"""
    epoch = query.optional_int("epoch")
    class_code = query.optional_int("class")
    metric = (request.args.get("metric") or "").strip() or None

    stmt = db.select(LandscapeMetric).order_by(
        LandscapeMetric.class_, LandscapeMetric.metric
    )
    if epoch is not None:
        stmt = stmt.where(LandscapeMetric.epoch == epoch)
    if class_code is not None:
        stmt = stmt.where(LandscapeMetric.class_ == class_code)
    if metric:
        stmt = stmt.where(LandscapeMetric.metric == metric)
    stmt = stmt.where(query.district_filter(LandscapeMetric.district))

    if not db_state.available():
        return jsonify(query.empty_data())
    try:
        rows = db.session.scalars(stmt).all()
        db_state.mark_up()
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return jsonify(query.empty_data())
    return jsonify(query.serialize_or_fallback(rows, _landscape_to_dict))


def _landscape_to_dict(r):
    return {
        "epoch": r.epoch,
        "district": r.district,
        "class": r.class_,
        "metric": r.metric,
        "value": r.value,
    }
