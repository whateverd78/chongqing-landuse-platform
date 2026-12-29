# -*- coding: utf-8 -*-
"""为本地 3D 地形生成 CLCD 六期与 GlobeLand30 三期地表覆盖贴图，并更新 meta.json。"""
from __future__ import annotations
import json
import math
import sys
from pathlib import Path

_MAIN = Path(__file__).resolve().parents[2]
_DATA = _MAIN.parent / "data" / "清洗后的数据"
for _p in (_MAIN, _MAIN.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
import geopandas as gpd
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import from_bounds
from rasterio.warp import reproject, Resampling
from scipy.ndimage import distance_transform_edt
from PIL import Image

from analysis.common import landcover as lc

OUT = _MAIN / "backend" / "app" / "static" / "terrain3d"
CLASS_COLORS = {10: (253, 233, 169), 20: (26, 152, 80), 30: (166, 217, 106), 40: (33, 102, 172), 50: (215, 48, 39), 60: (189, 189, 189)}


def rr(path, bounds, cols, rows, resampling):
    with rasterio.open(path) as src:
        dest = np.full((rows, cols), np.nan, dtype="float32")
        reproject(
            source=rasterio.band(src, 1), destination=dest,
            src_transform=src.transform, src_crs=src.crs,
            dst_transform=from_bounds(bounds[0], bounds[1], bounds[2], bounds[3], cols, rows),
            dst_crs=src.crs, src_nodata=src.nodata, dst_nodata=np.nan,
            resampling=resampling,
        )
    return dest


def fill(a):
    ok = np.isfinite(a)
    if ok.all():
        return a
    idx = distance_transform_edt(~ok, return_distances=False, return_indices=True)
    return a[idx[0], idx[1]]


def hillshade(h):
    gy, gx = np.gradient(h, 1.0, 1.0)
    slope = np.pi / 2 - np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    az = math.radians(315); alt = math.radians(45)
    shade = math.sin(alt) * np.sin(slope) + math.cos(alt) * np.cos(slope) * np.cos(az - aspect)
    return np.clip(shade, 0, 1)


def reclass(a, m):
    out = np.zeros(a.shape, dtype=np.uint8)
    aa = np.nan_to_num(a, nan=-1).astype(int)
    for s, d in m.items():
        out[aa == s] = d
    return out


def rgba(cls, shade, mask):
    h, w = cls.shape
    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    for code, color in CLASS_COLORS.items():
        rgb[cls == code] = color
    rgb = np.clip(rgb.astype(np.float32) * np.clip(shade, 0.62, 1.0)[..., None], 0, 255).astype(np.uint8)
    return np.dstack([rgb, np.where(mask, 255, 0).astype(np.uint8)])


def main():
    meta = json.loads((OUT / "meta.json").read_text(encoding="utf-8"))
    bounds = meta["bounds"]
    tc, tr = meta["textureCols"], meta["textureRows"]
    city = gpd.read_file(_DATA / "行政边界" / "重庆市行政边界.gpkg").geometry.union_all()
    mask = geometry_mask([city], out_shape=(tr, tc), transform=from_bounds(bounds[0], bounds[1], bounds[2], bounds[3], tc, tr), invert=True, all_touched=True)
    dem = fill(rr(_DATA / "DEM" / "重庆市_DEM_30m.tif", bounds, tc, tr, Resampling.bilinear))
    shade = hillshade(dem)
    clcd_years = [2000, 2005, 2010, 2015, 2020, 2025]
    globe_years = [2000, 2010, 2020]
    for y in clcd_years:
        cls = reclass(rr(_DATA / "CLCD" / f"CLCD_{y}_重庆_30m.tif", bounds, tc, tr, Resampling.nearest), lc.RECLASS_CLCD_TO_SIX)
        Image.fromarray(rgba(cls, shade, mask), "RGBA").save(OUT / f"terrain_clcd_{y}.png", optimize=True)
        print("clcd", y)
    for y in globe_years:
        cls = reclass(rr(_DATA / "地表覆盖" / f"GlobeLand30_{y}_重庆_30m.tif", bounds, tc, tr, Resampling.nearest), lc.RECLASS_GLC_TO_SIX)
        Image.fromarray(rgba(cls, shade, mask), "RGBA").save(OUT / f"terrain_globe_{y}.png", optimize=True)
        print("globe", y)
    meta["textures"] = {
        "terrain": "/static/terrain3d/terrain_base.png",
        "clcd": {str(y): f"/static/terrain3d/terrain_clcd_{y}.png" for y in clcd_years},
        "globe": {str(y): f"/static/terrain3d/terrain_globe_{y}.png" for y in globe_years},
    }
    meta["clcdYears"] = clcd_years
    meta["globeYears"] = globe_years
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("meta updated")


if __name__ == "__main__":
    main()
