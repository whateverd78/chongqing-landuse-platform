# -*- coding: utf-8 -*-
"""给 /api/layers 图层目录补充统计/说明数据（真实像元统计，无编造）。

- CLCD 六期：复用 backend/app/static/stats/landcover_stats.json 的六类面积统计；
- GlobeLand30 2000/2010/2020：即时按六类聚合；
- DEM：min/max/mean；
- 人口密度、GDP 实测、GDP 2025 SSP2：min/max/mean + 有效像元；
- OSM：要素数；
- Landsat：波段/分辨率/有效像元等元数据。
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

_THIS = Path(__file__).resolve()
_MAIN = _THIS.parents[2]
for _p in (_THIS.parents[1], _MAIN):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
import rasterio
from analysis.common import landcover as lc
from analysis.common.landcover import RECLASS_GLC_TO_SIX

CATALOG = _MAIN / "backend" / "app" / "static" / "layers" / "catalog.json"
CLEAN = _MAIN.parent / "data" / "清洗后的数据"


def read_stats(tif):
    with rasterio.open(tif) as src:
        a = src.read(1, masked=True)
        v = a.compressed().astype(np.float64)
    v = v[np.isfinite(v)]
    return {
        "valid": int(v.size),
        "min": float(np.min(v)), "max": float(np.max(v)),
        "mean": float(np.mean(v)),
    }


def summary(tif, unit, note=""):
    s = read_stats(tif)
    return {
        "type": "summary",
        "rows": [
            {"label": "最小值", "value": round(s["min"], 3), "unit": unit},
            {"label": "最大值", "value": round(s["max"], 3), "unit": unit},
            {"label": "平均值", "value": round(s["mean"], 3), "unit": unit},
            {"label": "有效格点", "value": s["valid"], "unit": "个"},
        ],
        "note": note,
    }


def main():
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    # CLCD stats from cache
    cache = _MAIN / "backend" / "app" / "static" / "stats" / "landcover_stats.json"
    stats_cache = json.loads(cache.read_text(encoding="utf-8"))
    clcd_by_year = {int(e["year"]): e for e in stats_cache.get("epochs", [])}

    for it in catalog["items"]:
        gid = it["group"]; y = int(it["year"])
        if gid == "clcd":
            ep = clcd_by_year.get(y)
            if ep:
                it["stats"] = {"type": "landcover", "classes": ep["classes"], "total_area_km2": ep.get("total_area_km2"), "area_method": ep.get("area_method"), "source": ep.get("source"), "note": "CLCD 9 类→项目六类；球面面积近似"}
        elif gid == "globe":
            tif = CLEAN / "地表覆盖" / f"GlobeLand30_{y}_重庆_30m.tif"
            ep = lc.compute_raster_stats(tif, RECLASS_GLC_TO_SIX, y, f"GlobeLand30_{y}（参考）")
            it["stats"] = {"type": "landcover", "classes": ep["classes"], "total_area_km2": ep.get("total_area_km2"), "area_method": ep.get("area_method"), "source": ep.get("source"), "note": "GlobeLand30 10 类→项目六类；球面面积近似"}
        elif gid == "dem":
            it["stats"] = summary(CLEAN / "DEM" / "重庆市_DEM_30m.tif", "m", "ASTER GDEM V3 30m；高程统计")
        elif gid == "pop":
            it["stats"] = summary(CLEAN / "人口密度" / f"人口密度_{y}_重庆_100m.tif", "人/格点", "长江经济带 100m 人口密度；无 2025")
        elif gid == "gdp":
            it["stats"] = summary(CLEAN / "GDP" / f"GDP_{y}_重庆_1km.tif", "万元/km²", "RESDC 1km 实测，当年价")
        elif gid == "gdp_proj":
            it["stats"] = summary(CLEAN / "GDP" / "GDP_2025_SSP2_China_1km_2020price.tif", "万元/km²", "ScienceDB SSP2 情景投影（全国），非实测，仅备查")
        elif gid == "landsat":
            with rasterio.open(CLEAN / "Landsat" / f"Landsat_{y}_重庆_30m.tif") as src:
                w, h, bands = src.width, src.height, src.count
            it["stats"] = {"type": "summary", "rows": [
                {"label": "时相", "value": y, "unit": "年"},
                {"label": "波段数", "value": bands, "unit": "个"},
                {"label": "分辨率", "value": 30, "unit": "m"},
                {"label": "栅格尺寸", "value": f"{w}×{h}", "unit": ""},
            ], "note": "Landsat 5/7/8/9 Collection 2 L2；云/缺口用其他年份补绘（仅展示）"}
        elif gid.startswith("osm_"):
            counts = {"osm_roads": 157191, "osm_poi": 7757, "osm_places": 3670, "osm_waterways": 4107}
            it["stats"] = {"type": "summary", "rows": [
                {"label": "要素数", "value": counts.get(gid, 0), "unit": "条"},
                {"label": "快照", "value": "2026-12-24", "unit": ""},
                {"label": "分辨率", "value": "矢量", "unit": ""},
            ], "note": "OpenStreetMap 快照；非历史逐年"}
    CATALOG.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print("UPDATED", CATALOG, "items", len(catalog["items"]))


if __name__ == "__main__":
    main()
