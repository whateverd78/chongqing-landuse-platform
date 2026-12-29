# -*- coding: utf-8 -*-
"""T1b/T1c：距离河流/道路距离因子（OSM 2026-12-24 快照，30m，单位米）。

- 河流：OSM_重庆_水系.gpkg；道路：OSM_重庆_道路.gpkg；
- 先投影到 EPSG:4527 作栅格化/欧氏距离，再重投影回 DEM 的 EPSG:4490 网格；
- 该步使用 2026 现状交通/水系，不是历史逐年；需在论文/图注中如实说明。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from common.io import load_config, require
from terrain_factors import _distance_factor


def main() -> None:
    cfg = load_config()
    ref = require(cfg["paths"]["dem_mosaic"], "T1b/c 需要 DEM")
    factors = Path(cfg["paths"]["factors_dir"])
    clean = Path(cfg["paths"]["cleaned_root"])
    # 两个 OSM 图层都是 EPSG:4490 清 cleaning 产物
    river = clean / "OSM" / "OSM_重庆_水系.gpkg"
    road = clean / "OSM" / "OSM_重庆_道路.gpkg"
    require(river, "OSM 水系")
    require(road, "OSM 道路")
    _distance_factor(river, ref, factors / "dist_river.tif", "OSM 水系（2026-12-24）")
    _distance_factor(road, ref, factors / "dist_road.tif", "OSM 道路（2026-12-24）")
    print("T1b/T1c done", factors, flush=True)


if __name__ == "__main__":
    main()
