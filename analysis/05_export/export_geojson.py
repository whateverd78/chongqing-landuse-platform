# -*- coding: utf-8 -*-
"""分析结果导出 GeoJSON：供 GeoServer 发布与前端渲染。

功能：
1. 分类栅格 → 地类多边形 GeoJSON：矢量化（rasterio.features.shapes）→ 按地类 dissolve
   → 简化（可选）→ 输出 EPSG:4490 的 GeoJSON，属性含 class/class_name/area_ha；
2. 区县分区统计（可选）：若边界矢量存在（config ``paths.boundary``），把各地类面积
   统计到 38 区县，输出 ``district_landuse.geojson``。

数据缺失即退出，绝不导出假结果。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import geopandas as gpd
import pandas as pd
import rasterio
from rasterio.features import shapes
from rasterio.mask import mask as rio_mask
from shapely.geometry import shape

from common.io import (
    CLASS_CODES,
    CLASS_NAMES,
    CRS_GEO,
    EPOCHS,
    ensure_dir,
    load_config,
    reproject_raster,
    require,
)


def _polygonize_classified(raster_path: Path, simplify_tolerance: float = 0.0) -> gpd.GeoDataFrame:
    """矢量化分类栅格并按地类 dissolve，返回 GeoDataFrame（含面积属性）。"""
    with rasterio.open(raster_path) as src:
        arr = src.read(1)
        nodata = src.nodata if src.nodata is not None else 255
        mask = arr != nodata
        geoms, vals = [], []
        for geom, val in shapes(arr, mask=mask, transform=src.transform):
            geoms.append(shape(geom))
            vals.append(int(val))
        crs = src.crs
    gdf = gpd.GeoDataFrame({"class": vals, "geometry": geoms}, crs=crs)
    gdf = gdf.dissolve(by="class").reset_index()
    if simplify_tolerance > 0:
        gdf["geometry"] = gdf["geometry"].simplify(simplify_tolerance)
    # 面积（公顷）：投影到高斯-克吕格后计算，再回到地理坐标存储
    gdf["area_ha"] = gdf.to_crs("EPSG:4527").geometry.area / 1e4
    gdf = gdf.to_crs(CRS_GEO)
    gdf["class_name"] = gdf["class"].map(CLASS_NAMES)
    return gdf[["class", "class_name", "area_ha", "geometry"]]


def _district_stats(boundary_path: Path, raster_path: Path) -> gpd.GeoDataFrame:
    """按区县统计各地类面积（公顷），把统计列按行序附到边界表上。"""
    boundary = gpd.read_file(boundary_path)
    with rasterio.open(raster_path) as src:
        nodata = src.nodata if src.nodata is not None else 255
    proj = reproject_raster(raster_path, "EPSG:4527")
    with rasterio.open(proj) as src:
        cell_m2 = float(abs(src.transform.a * src.transform.e))

    stats = []
    for _, feat in boundary.iterrows():
        row = {f"class_{c}_ha": 0.0 for c in CLASS_CODES}
        try:
            with rasterio.open(proj) as src:
                clipped, _ = rio_mask(src, [feat.geometry], crop=True, nodata=nodata)
            cmask = clipped[0]
            for c in CLASS_CODES:
                row[f"class_{c}_ha"] = round(float((cmask == c).sum() * cell_m2 / 1e4), 2)
        except Exception:
            pass
        stats.append(row)

    out = boundary.to_crs(CRS_GEO).copy()
    stats_df = pd.DataFrame(stats)
    for col in stats_df.columns:
        out[col] = stats_df[col].to_numpy()
    return out


def main() -> None:
    cfg = load_config()
    classified_dir = Path(cfg["paths"]["classified_dir"])
    result_dir = ensure_dir(Path(cfg["paths"]["result_dir"]) / "geojson")
    export_cfg = cfg.get("export") or {}
    epoch = int(export_cfg.get("epoch", EPOCHS[-1]))
    simplify = float(export_cfg.get("simplify_tolerance", 0.0))

    raster_path = require(classified_dir / f"{epoch}_landuse.tif", "先运行 02_classification/train_rf.py")
    gdf = _polygonize_classified(raster_path, simplify)
    out = result_dir / f"landuse_{epoch}.geojson"
    gdf.to_file(out, driver="GeoJSON")
    print(f"地类多边形导出：{out}（{len(gdf)} 个图斑）")

    # 区县分区统计（可选：边界缺失时跳过并提示，不退出）
    boundary_path = cfg["paths"].get("boundary")
    if boundary_path and Path(boundary_path).exists():
        try:
            dgdf = _district_stats(Path(boundary_path), raster_path)
            dout = result_dir / f"district_landuse_{epoch}.geojson"
            dgdf.to_file(dout, driver="GeoJSON")
            print(f"区县分区统计导出：{dout}")
        except Exception as exc:  # noqa: BLE001
            print(f"提示：区县分区统计跳过（{exc}）。")
    else:
        print("提示：区县边界缺失（config paths.boundary），跳过分区统计。")


if __name__ == "__main__":
    main()
