# -*- coding: utf-8 -*-
"""地形与距离因子：DEM → 坡度/坡向；距河流、距道路距离因子。

流程：
1. 读取拼接后的 DEM（config ``paths.dem_mosaic``）；
2. 重投影到 CGCS2000 高斯-克吕格 EPSG:4527（等距，保证坡度/距离的米制正确性）；
3. 用 numpy 梯度法求坡度/坡向，再重投影回 EPSG:4490 存储；
4. 对河流/道路矢量（config ``paths.river``/``paths.road``，缺失则用 raw_root 下约定路径）
   栅格化后做欧氏距离变换，输出「距河流/距道路」距离因子（米）。

数据缺失即退出，绝不生成假因子。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import numpy as np
import rasterio
from scipy.ndimage import distance_transform_edt

from common.io import (
    CRS_AREA,
    CRS_GEO,
    ensure_dir,
    load_config,
    rasterize_geometries,
    read_vector,
    reproject_raster,
    require,
    write_raster,
)

# 坡度/坡向计算使用的坡度角参考（单位：度），见 Horn(1981) 的梯度法
DEG = 180.0 / np.pi


def _slope_aspect(dem_proj: np.ndarray, cell_x: float, cell_y: float):
    """由投影后 DEM 计算坡度(°)与坡向(°，北=0 顺时针)。返回 (slope, aspect)。"""
    # dem: (rows, cols)；rows 对应南北向，cols 对应东西向
    dzdy, dzdx = np.gradient(dem_proj, cell_y, cell_x)
    # 坡度：梯度模的反正切
    slope = np.arctan(np.hypot(dzdx, dzdy)) * DEG
    # 坡向：天文方位角，0°=北、90°=东、180°=南、270°=西
    aspect = np.mod(np.arctan2(-dzdx, dzdy) * DEG, 360.0)
    # 平地区（梯度≈0）坡向约定为 -1（无坡向）
    flat = np.hypot(dzdx, dzdy) < 1e-6
    aspect = np.where(flat, -1.0, aspect)
    return slope, aspect


def _distance_factor(line_path: Path, ref_path: Path, out_path: Path, hint: str) -> None:
    """把线矢量栅格化到 ref 栅格网格，输出与 ref 完全同网格的欧氏距离（米）。"""
    from rasterio.warp import Resampling, reproject

    require(line_path, hint)
    gdf = read_vector(line_path).to_crs(CRS_AREA)
    proj_ref = reproject_raster(ref_path, CRS_AREA)
    with rasterio.open(proj_ref) as src:
        proj_arr = src.read(1)
        proj_transform = src.transform
        cell = float(abs(src.transform.a))  # 假定等距投影下 a≈e
    with rasterio.open(ref_path) as ref:
        ref_arr = ref.read(1)
        ref_transform = ref.transform
        ref_nodata = ref.nodata
    valid = np.isfinite(ref_arr)
    if ref_nodata is not None:
        valid &= ref_arr != ref_nodata
    # 栅格化线（all_touched 保证细线不被遗漏）
    line_mask = rasterize_geometries(
        [(g, 1) for g in gdf.geometry],
        out_shape=proj_arr.shape,
        transform=proj_transform,
        fill=0,
        default_value=1,
        all_touched=True,
    ).astype(bool)
    # 距离变换：非线像元到最近线像元的棋盘格步数 × 像元边长（米）
    dist = (distance_transform_edt(~line_mask) * cell).astype(np.float32)
    # 重投影回 DEM 目标网格（不是通用的 calculate_default_transform 网格），
    # 否则 shape/transform 会与 Landsat/DEM 不一致，PLUS/地理探测器无法堆叠。
    dst = np.full(ref_arr.shape, np.nan, dtype=np.float32)
    reproject(
        source=dist,
        destination=dst,
        src_transform=proj_transform,
        src_crs=CRS_AREA,
        dst_transform=ref_transform,
        dst_crs=CRS_GEO,
        src_nodata=None,
        dst_nodata=np.nan,
        resampling=Resampling.bilinear,
    )
    dst[~valid] = np.nan
    write_raster(out_path, dst, ref_transform, CRS_GEO, nodata=np.nan)
    print(f"距离因子完成：{out_path} ({ref_arr.shape[1]}x{ref_arr.shape[0]})")


def main() -> None:
    cfg = load_config()
    dem_path = require(cfg["paths"]["dem_mosaic"], "先运行 01_preprocess/mosaic_dem.py")
    slope_out = Path(cfg["paths"]["slope"])
    aspect_out = Path(cfg["paths"]["aspect"])
    factors_dir = Path(cfg["paths"]["factors_dir"])

    # ---------- 坡度 / 坡向 ----------
    proj_dem = reproject_raster(dem_path, CRS_AREA)
    with rasterio.open(proj_dem) as src:
        dem = src.read(1).astype(np.float32)
        transform = src.transform
        cell_x = float(abs(src.transform.a))
        cell_y = float(abs(src.transform.e))
        nodata = src.nodata

    dem = np.where(dem == nodata if nodata is not None else np.isnan(dem), np.nan, dem)
    valid = ~np.isnan(dem)
    slope, aspect = _slope_aspect(np.nan_to_num(dem, nan=0.0), cell_x, cell_y)
    # 把 DEM 无数据区同步置为无数据（坡度/坡向）
    slope = np.where(valid, slope, np.nan)
    aspect = np.where(valid, aspect, np.nan)

    # 存储回 EPSG:4490（先写投影中间件，再重投影）
    slope_tmp = write_raster(
        Path(str(slope_out) + "_proj.tif"), slope, transform, CRS_AREA, nodata=np.nan
    )
    aspect_tmp = write_raster(
        Path(str(aspect_out) + "_proj.tif"), aspect, transform, CRS_AREA, nodata=np.nan
    )
    reproject_raster(slope_tmp, CRS_GEO, dst_path=slope_out, resampling="bilinear")
    reproject_raster(aspect_tmp, CRS_GEO, dst_path=aspect_out, resampling="bilinear")
    Path(slope_tmp).unlink(missing_ok=True)
    Path(aspect_tmp).unlink(missing_ok=True)
    print(f"坡度完成：{slope_out}；坡向完成：{aspect_out}")

    # ---------- 距河流 / 距道路 距离因子 ----------
    ensure_dir(factors_dir)
    river_path = cfg["paths"].get("river")
    road_path = cfg["paths"].get("road")
    if river_path is None:
        river_path = cfg["paths"]["raw_root"] / "river" / "river.shp"
    if road_path is None:
        road_path = cfg["paths"]["raw_root"] / "road" / "road.shp"

    _distance_factor(
        river_path, dem_path, factors_dir / "dist_river.tif", "河流矢量（shp/gpkg）"
    )
    _distance_factor(
        road_path, dem_path, factors_dir / "dist_road.tif", "道路矢量（shp/gpkg）"
    )


if __name__ == "__main__":
    main()
