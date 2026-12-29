# -*- coding: utf-8 -*-
"""冷热点分析：Getis-Ord Gi* 识别土地利用变化的热点/冷点。

流程：
1. 读取六期分类栅格，重投影到 CGCS2000 高斯-克吕格（EPSG:4527）；
2. 计算每个 30m 像元的变化频次（0..5，六期之间发生地类转换的次数）；
3. 聚合到规则渔网网格（默认 1km，可在 config ``change_analysis.hotspot_cell`` 覆盖）；
4. 以网格为单元、按八邻域（queen）空间权重计算 Getis-Ord Gi* 统计量；
5. 按 95% 置信区间（|Z|>1.96）判识热点（Gi*>1.96）与冷点（Gi*<-1.96），输出 GeoJSON。

文献依据：Getis & Ord (1992) 局部 G 统计量，是空间热点探测的标准方法。
数据缺失即退出，绝不编造热点。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import numpy as np
import rasterio
from rasterio.transform import Affine
from shapely.geometry import Polygon

from common.io import (
    CLASS_CODES,
    CRS_AREA,
    EPOCHS,
    ensure_dir,
    load_config,
    reproject_raster,
    require,
)


def _change_frequency(raster_paths: list[Path]) -> tuple[np.ndarray, rasterio.Affine, int]:
    """把六期分类栅格重投影到 EPSG:4527，返回 (变化频次数组, transform, nodata)。"""
    arrays = []
    transform = nodata = None
    shape = None
    for p in raster_paths:
        proj = reproject_raster(p, CRS_AREA)
        with rasterio.open(proj) as src:
            arr = src.read(1)
            if shape is None:
                shape = arr.shape
                transform = src.transform
                nodata = src.nodata if src.nodata is not None else 255
            else:
                if arr.shape != shape:
                    raise SystemExit(
                        "数据缺口：各期栅格网格不一致，需统一重采样，获取方式见 docs/01_数据下载指南.md"
                    )
        arrays.append(arr)
    stack = np.stack(arrays, axis=0)
    valid = np.all(stack != nodata, axis=0) & np.all(np.isin(stack, CLASS_CODES), axis=0)
    freq = np.zeros(shape, dtype=np.uint8)
    for i in range(len(arrays) - 1):
        chg = stack[i] != stack[i + 1]
        freq += chg.astype(np.uint8)
    freq = np.where(valid, freq, nodata)
    return freq, transform, nodata


def _aggregate_grid(arr: np.ndarray, transform, cell_size_m: float):
    """把 30m 变化频次栅格聚合到 cell_size_m 渔网，返回 (网格值, 网格行列数, 网格transform)。"""
    res = abs(transform.a)
    factor = max(1, int(round(cell_size_m / res)))
    h, w = arr.shape
    # 裁到整倍数
    hh, ww = (h // factor) * factor, (w // factor) * factor
    crop = arr[:hh, :ww]
    valid = crop != 255
    # reshape 聚合：求和 + 计数
    groups_h, groups_w = hh // factor, ww // factor
    reshaped = crop.reshape(groups_h, factor, groups_w, factor)
    counts = reshaped.sum(axis=(1, 3)).astype(np.float64)  # 变化频次和
    valid_count = valid[:hh, :ww].reshape(groups_h, factor, groups_w, factor).sum(axis=(1, 3))
    density = np.divide(counts, valid_count, out=np.zeros_like(counts), where=valid_count > 0)
    grid_transform = Affine(transform.a * factor, transform.b, transform.c,
                            transform.d, transform.e * factor, transform.f)
    return density, groups_h, groups_w, grid_transform


def _getis_ord_gstar(values: np.ndarray, include_self: bool = True) -> np.ndarray:
    """对二维网格值计算 Getis-Ord Gi*（八邻域、二值权重）。values 中 NaN 视为无观测。"""
    n_rows, n_cols = values.shape
    flat = values.ravel()
    # 有效观测掩码
    valid = ~np.isnan(flat)
    x = np.where(valid, flat, 0.0)
    n = int(valid.sum())
    if n < 4:
        raise SystemExit("数据缺口：有效网格过少，无法做空间统计，获取方式见 docs/01_数据下载指南.md")
    mean = x[valid].mean()
    sd = x[valid].std(ddof=1)
    if sd == 0 or not np.isfinite(sd):
        sd = 1e-12
    g = np.full(flat.shape, np.nan)
    for idx in np.flatnonzero(valid):
        r, c = divmod(idx, n_cols)
        # 八邻域（含自身，Gi* 允许 j=i）
        nbrs = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                rr, cc = r + dr, c + dc
                if 0 <= rr < n_rows and 0 <= cc < n_cols:
                    j = rr * n_cols + cc
                    if valid[j]:
                        nbrs.append(j)
        sum_w = len(nbrs)
        sum_wx = x[nbrs].sum()
        numerator = sum_wx - mean * sum_w
        denominator = sd * np.sqrt((n * sum_w - sum_w * sum_w) / (n - 1))
        g[idx] = numerator / denominator if denominator else 0.0
    return g.reshape(n_rows, n_cols)


def main() -> None:
    cfg = load_config()
    classified_dir = Path(cfg["paths"]["classified_dir"])
    rasters = [require(classified_dir / f"{e}_landuse.tif", "先运行 02_classification/train_rf.py")
               for e in EPOCHS]

    cell = float((cfg.get("change_analysis") or {}).get("hotspot_cell", 1000.0))

    freq, transform, nodata = _change_frequency(rasters)
    density, gh, gw, grid_transform = _aggregate_grid(freq, transform, cell)

    gstar = _getis_ord_gstar(density)

    # 判识冷热点（95% 置信：|Z|>1.96）
    import geopandas as gpd
    from shapely.geometry import Polygon

    features = []
    res = abs(grid_transform.a)
    for r in range(gh):
        for c in range(gw):
            z = gstar[r, c]
            if np.isnan(z):
                continue
            if z > 1.96:
                cls = "hot"
            elif z < -1.96:
                cls = "cold"
            else:
                cls = "not_sig"
            # 网格单元四角（左上/右下），构造规则多边形
            x_min, y_max = grid_transform * (c, r)
            x_max, y_min = grid_transform * (c + 1, r + 1)
            poly = Polygon([
                (x_min, y_min), (x_max, y_min), (x_max, y_max), (x_min, y_max),
            ])
            features.append({
                "geometry": poly,
                "grid_row": r, "grid_col": c,
                "change_density": round(float(density[r, c]), 4),
                "gi_zscore": round(float(z), 4),
                "type": cls,
            })

    if not features:
        raise SystemExit("数据缺口：无法生成有效网格，检查栅格范围，获取方式见 docs/01_数据下载指南.md")

    gdf = gpd.GeoDataFrame(features, crs=CRS_AREA)
    gdf = gdf.to_crs("EPSG:4490")
    result_dir = ensure_dir(Path(cfg["paths"]["result_dir"]) / "hotspot")
    out = result_dir / "hotspot_grid.geojson"
    gdf.to_file(out, driver="GeoJSON")

    counts = gdf["type"].value_counts().to_dict()
    print(f"冷热点分析完成：{out}")
    print(f"  热点 {counts.get('hot', 0)} 个、冷点 {counts.get('cold', 0)} 个、不显著 {counts.get('not_sig', 0)} 个")


if __name__ == "__main__":
    main()
