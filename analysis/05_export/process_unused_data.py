# -*- coding: utf-8 -*-
"""清洗原已下载但未使用的数据：CNLUCC（1980–2020）、夜间灯光（2000–2020）、WorldPop 2025。

输出到 `清洗后的数据/`，供 2D 图层、因子与文档使用；不编造任何值。
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

_MAIN = Path(__file__).resolve().parents[2]
_DATA = _MAIN.parent / "data" / "清洗后的数据"
_RAW = _MAIN.parent / "data" / "原始数据"
_ANALYSIS = _MAIN / "analysis"
for _p in (_MAIN, _MAIN.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
import geopandas as gpd
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import from_bounds
from rasterio.warp import reproject, Resampling
from PIL import Image

from analysis.common import landcover as lc

CLASS_COLORS = {10: (253, 233, 169), 20: (26, 152, 80), 30: (166, 217, 106), 40: (33, 102, 172), 50: (215, 48, 39), 60: (189, 189, 189)}
BLUES = [(247, 251, 255), (222, 235, 247), (158, 202, 225), (66, 146, 198), (8, 81, 156), (8, 48, 107)]


def city_mask(bounds, width, height):
    city = gpd.read_file(_DATA / "行政边界" / "重庆市行政边界.gpkg").geometry.union_all()
    tr = from_bounds(*bounds, width, height)
    return geometry_mask([city], out_shape=(height, width), transform=tr, invert=True, all_touched=True), tr


def sample_to_grid(src_path, bounds, width, height, resampling, nodata_value=np.nan):
    with rasterio.open(src_path) as src:
        dest = np.full((height, width), nodata_value, dtype="float32")
        reproject(
            source=rasterio.band(src, 1), destination=dest,
            src_transform=src.transform, src_crs=src.crs,
            dst_transform=from_bounds(*bounds, width, height), dst_crs="EPSG:4490",
            src_nodata=src.nodata, dst_nodata=nodata_value,
            resampling=resampling,
        )
    return dest


def cnlucc_six(a):
    out = np.zeros(a.shape, dtype=np.uint8)
    x = np.nan_to_num(a, nan=255).astype(int)
    # 1980/1985 等期用 11/12（水田/旱地），部分期用 111–114、121–124 三级编码
    out[((x >= 11) & (x <= 12)) | ((x >= 111) & (x <= 114)) | ((x >= 121) & (x <= 124))] = 10
    out[(x >= 21) & (x <= 24)] = 20
    out[(x >= 31) & (x <= 33)] = 30
    out[(x >= 41) & (x <= 46)] = 40
    out[(x >= 51) & (x <= 53)] = 50
    out[(x >= 61) & (x <= 67)] = 60
    out[x == 255] = 255
    return out


def save_png(rgba, path):
    Image.fromarray(rgba, "RGBA").save(path, optimize=True)


def write_grid(path, arr, transform, nodata, dtype="uint8"):
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1,
                       dtype=dtype, crs="EPSG:4490", transform=transform, nodata=nodata,
                       compress="lzw") as dst:
        dst.write(arr.astype(dtype), 1)


def class_rgba(arr, mask):
    h, w = arr.shape
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    for code, color in CLASS_COLORS.items():
        rgb[arr == code] = color
    a = np.where(mask & (arr != 255), 255, 0).astype(np.uint8)
    return np.dstack([rgb, a])


def blue_rgba(vals, mask):
    v = np.where(np.isfinite(vals), vals, np.nan)
    lo, hi = np.nanpercentile(v[mask], [2, 98]) if mask.any() else (0, 1)
    t = np.clip((v - lo) / max(hi - lo, 1e-9), 0, 1)
    t = np.log1p(t * 20) / np.log1p(20)
    rgb = np.zeros((*t.shape, 3), dtype=np.uint8)
    anchors = np.linspace(0, 1, len(BLUES))
    for i in range(len(BLUES) - 1):
        m = (t >= anchors[i]) & (t <= anchors[i + 1])
        k = ((t[m] - anchors[i]) / (anchors[i + 1] - anchors[i]))[:, None] if m.any() else None
        if m.any():
            rgb[m] = (np.array(BLUES[i]) * (1 - k) + np.array(BLUES[i + 1]) * k).astype(np.uint8)
    return np.dstack([rgb, np.where(mask, 255, 0).astype(np.uint8)])


def main():
    bounds = [105.287216, 28.164127, 110.19043, 32.212044]
    W, H = 588, 486  # 1km
    mask, tr = city_mask(bounds, W, H)

    # ---------- CNLUCC ----------
    cn_paths = {
        1980: _RAW / "CNLUCC/_extracted/1980年中国土地利用现状遥感监测数据/Lucc1980/lucc1980",
        1990: _RAW / "CNLUCC/_extracted/1990年中国土地利用现状遥感监测数据/lucc1990/lucc1990",
        1995: _RAW / "CNLUCC/_extracted/1995年中国土地利用现状遥感监测数据/lucc1995/lucc95",
        2000: _RAW / "CNLUCC/_extracted/2000年中国土地利用现状遥感监测数据/lucc2000/lucc2000",
        2005: _RAW / "CNLUCC/_extracted/2005年中国土地利用现状遥感监测数据/lucc2005/lucc2005",
        2010: _RAW / "CNLUCC/_extracted/2010年中国土地利用现状遥感监测数据/lucc2010/lucc2010",
        2015: _RAW / "CNLUCC/_extracted/2015年中国土地利用现状遥感监测数据/lucc2015",
        2020: _RAW / "CNLUCC/_extracted/2020年/ld2020",
    }
    out_cn = _DATA / "CNLUCC"
    out_cn.mkdir(exist_ok=True)
    for year, p in cn_paths.items():
        arr = sample_to_grid(p, bounds, W, H, Resampling.nearest, 255)
        cls = cnlucc_six(arr)
        cls = np.where(mask, cls, 255).astype(np.uint8)
        tif = out_cn / f"CNLUCC_{year}_重庆_1km.tif"
        write_grid(tif, cls, tr, 255, "uint8")
        print("cnlucc", year, int((cls != 255).sum()))

    # ---------- 夜间灯光 ----------
    night = {
        2000: _RAW / "中国夜间灯光/_extracted/DMSP2000/dmsp2000",
        2005: _RAW / "中国夜间灯光/_extracted/DMSP2005/DMSP2005/dmsp2005",
        2010: _RAW / "中国夜间灯光/_extracted/DMSP2010/DMSP2010/dmsp2010",
        2015: _RAW / "中国夜间灯光/_extracted/NPP2015/NPP2015/npp2015",
        2020: _RAW / "中国夜间灯光/_extracted/NPP2020/NPP2020/npp2020",
    }
    out_nl = _DATA / "夜间灯光"
    out_nl.mkdir(exist_ok=True)
    for year, p in night.items():
        res = Resampling.bilinear if year >= 2015 else Resampling.nearest
        arr = sample_to_grid(p, bounds, W, H, res, -9999.0)
        arr = np.where(np.isfinite(arr) & (arr > -9000), arr, np.nan)
        arr = np.where(arr < 0, 0, arr)
        arr = np.where(mask & np.isfinite(arr), arr, -9999.0)
        tif = out_nl / f"夜间灯光_{year}_重庆_1km.tif"
        write_grid(tif, arr, tr, -9999, "float32")
        print("nightlight", year, int(np.isfinite(arr).sum()), float(np.nanmax(arr)))

    # ---------- WorldPop 2025（如已下载） ----------
    wp = _RAW / "WorldPop_2025/chn_pop_2025_CN_100m_R2025A_v1.tif"
    if wp.exists():
        w100, h100 = 5880, 4860
        mask100, tr100 = city_mask(bounds, w100, h100)
        arr = sample_to_grid(wp, bounds, w100, h100, Resampling.bilinear, np.nan)
        arr = np.clip(arr, 0, None)
        arr = np.where(mask100 & np.isfinite(arr), arr, -9999.0)
        out_pop = _DATA / "人口密度"
        tif = out_pop / "人口密度_2025_重庆_100m.tif"
        write_grid(tif, arr, tr100, -9999, "float32")
        print("worldpop 2025", int(np.isfinite(arr).sum()), float(np.nanmax(arr)))
    else:
        print("WorldPop 2025 not ready")


if __name__ == "__main__":
    main()
