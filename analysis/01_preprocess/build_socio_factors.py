# -*- coding: utf-8 -*-
"""T1d：把人口、GDP、夜间灯光对齐到 30m DEM/Landsat 网格。

数据与年份口径（不编造）：
- 人口因子（base/pop_density.tif）：2025 WorldPop 100m（估算/alpha，非普查）；
- GDP 因子（base/gdp_density.tif）：2020 年 RESDC 1km 实测（2025 实测 GDP 缺口，不使用 SSP2 投影冒充实测）；
- 夜间灯光 base/nightlight.tif：2020 年；nightlight_{epoch}.tif 用于分类特征：
  2000/2005/2010/2015/2020 采用各自年份，2025 使用 2020 最近可用时相（缺口如实记录）。
- 输出均为 EPSG:4490、float32、nodata=-9999，与 DEM/Landsat 同网格。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import rasterio
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window

from common.io import ensure_dir, load_config, require

ROOT = Path(__file__).resolve().parents[2].parent  # data 的上级? 修正用下面常量
DATA = Path(__file__).resolve().parents[2].parent / "data" / "清洗后的数据"
CLEAN = Path(r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\data\清洗后的数据")
NODATA = -9999.0
EPOCHS = [2000, 2005, 2010, 2015, 2020, 2025]


def align_to(src_path: Path, ref_path: Path, out_path: Path, label: str, fill_zero: bool = False) -> None:
    ensure_dir(out_path.parent)
    with rasterio.open(ref_path) as ref:
        height, width, transform, crs = ref.height, ref.width, ref.transform, ref.crs
        ref_arr = ref.read(1)
        ref_nodata = ref.nodata
    city_valid = np.isfinite(ref_arr)
    if ref_nodata is not None:
        city_valid &= ref_arr != ref_nodata
    with rasterio.open(src_path) as src:
        profile = {
            "driver": "GTiff", "height": height, "width": width, "count": 1,
            "dtype": "float32", "crs": crs, "transform": transform,
            "nodata": NODATA, "compress": "lzw", "tiled": True,
            "blockxsize": 512, "blockysize": 512, "BIGTIFF": "IF_SAFER",
        }
        dst = np.full((height, width), NODATA, dtype=np.float32)
        t0 = time.time()
        reproject(
            source=rasterio.band(src, 1),
            destination=dst,
            src_transform=src.transform,
            src_crs=src.crs,
            src_nodata=src.nodata,
            dst_transform=transform,
            dst_crs=crs,
            dst_nodata=NODATA,
            resampling=Resampling.bilinear,
        )
        # 所有因子统一裁到市级 DEM 有效范围；人口在有效范围内缺失补 0
        # （WorldPop 只输出有住户的格网，空白处人口密度为 0）。
        if fill_zero:
            dst[city_valid & (dst == NODATA)] = 0.0
        dst[~city_valid] = NODATA
        with rasterio.open(out_path, "w", **profile) as out:
            out.write(dst, 1)
        valid = dst != NODATA
        print(f"{label}: {src_path.name} -> {out_path.name}; valid {int(valid.sum())}; "
              f"range {float(dst[valid].min()) if valid.any() else 'NA'}..{float(dst[valid].max()) if valid.any() else 'NA'}; {time.time()-t0:.1f}s", flush=True)


def main() -> None:
    cfg = load_config()
    ref = require(cfg["paths"]["dem_mosaic"], "T1d 需要 DEM 网格")
    fdir = Path(cfg["paths"]["factors_dir"])
    ensure_dir(fdir)

    # 夜间灯光：各期 + 2025 最近可用（2020）
    for y in EPOCHS:
        source_year = 2020 if y == 2025 else y
        src = CLEAN / "夜间灯光" / f"夜间灯光_{source_year}_重庆_1km.tif"
        require(src, f"夜间灯光 {source_year}")
        align_to(src, ref, fdir / f"nightlight_{y}.tif", f"nightlight_{y} (source {source_year})")
    # base 夜间灯光（PLUS/地理探测器 2025 基期）
    base_nl = fdir / "nightlight.tif"
    base_nl.write_bytes((fdir / "nightlight_2020.tif").read_bytes())
    # 人口 2025 WorldPop；GDP 2020 实测
    align_to(CLEAN / "人口密度" / "人口密度_2025_重庆_100m.tif", ref, fdir / "pop_density.tif", "pop_density 2025 WorldPop", fill_zero=True)
    align_to(CLEAN / "GDP" / "GDP_2020_重庆_1km.tif", ref, fdir / "gdp_density.tif", "gdp_density 2020 RESDC")
    print("T1d done", fdir, flush=True)


if __name__ == "__main__":
    main()
