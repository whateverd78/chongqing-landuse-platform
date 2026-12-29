# -*- coding: utf-8 -*-
"""GeoServer 图层代理：生成六期土地利用 WMS/WMTS 图层清单。

说明：图层清单只是「服务命名」，不是统计数据——命名规则与 README /
docker-compose 一致（工作区 cq，图层 cq:landuse_<年份>）。优先读 raster_asset
表里 category='landuse' 的登记；表为空或数据库不可用（无 Docker 回退）时按固定
命名规则兜底生成六期图层，绝不崩溃。
"""
from flask import current_app
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.extensions import db
from app.models import RasterAsset
from app.services import db_state

# 时相兜底（与 analysis/common/constants.py 的 EPOCHS 一致）
_DEFAULT_EPOCHS = [2000, 2005, 2010, 2015, 2020, 2025]


def build_landuse_layers():
    """返回六期土地利用图层清单（WMS/WMTS）。"""
    geoserver_url = current_app.config["GEOSERVER_URL"].rstrip("/")
    workspace = current_app.config.get("GEOSERVER_WORKSPACE", "cq")

    assets = []
    if db_state.available():
        try:
            assets = db.session.scalars(
                db.select(RasterAsset)
                .where(RasterAsset.category == "landuse")
                .order_by(RasterAsset.epoch, RasterAsset.id)
            ).all()
            db_state.mark_up()
        except (OperationalError, ProgrammingError):
            db_state.mark_down()
            assets = []

    layers = []
    if assets:
        for a in assets:
            epoch = int(a.epoch) if a.epoch is not None else None
            layers.append(_make_layer(a.name, f"{workspace}:{a.name}", epoch,
                                      geoserver_url, workspace))
    else:
        # 兜底：raster_asset 尚未登记（或数据库不可用）时，按约定命名生成六期图层
        for epoch in _DEFAULT_EPOCHS:
            layers.append(_make_layer(f"cq_landuse_{epoch}",
                                      f"{workspace}:landuse_{epoch}", epoch,
                                      geoserver_url, workspace))
    return layers


def _make_layer(name, layer, epoch, geoserver_url, workspace):
    """组装单个图层条目。"""
    return {
        "name": name,
        "layer": layer,
        "epoch": epoch,
        "wms_url": f"{geoserver_url}/{workspace}/wms",
        "wmts_url": f"{geoserver_url}/gwc/service/wmts",
    }
