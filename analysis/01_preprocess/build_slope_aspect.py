# -*- coding: utf-8 -*-
"""T1a：由正式 DEM 生成 30m 坡度/坡向（与 Landsat 同网格），分块读写控制内存。

- 输入：config paths.dem_mosaic（F 盘 DEM 副本）
- 输出：config paths.slope / paths.aspect；EPSG:4490，float32，nodata=-9999
- 该步不作任何“假数据”补洞；DEM 无效区输出 nodata。
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import rasterio
from rasterio.windows import Window

from common.io import ensure_dir, load_config, require

CHUNK_ROWS = 512
NODATA = -9999.0


def main() -> None:
    cfg = load_config()
    dem_path = require(cfg["paths"]["dem_mosaic"], "T0/T1 需要 F 盘 DEM 副本")
    slope_path = Path(cfg["paths"]["slope"])
    aspect_path = Path(cfg["paths"]["aspect"])
    ensure_dir(slope_path.parent)
    ensure_dir(aspect_path.parent)

    with rasterio.open(dem_path) as src:
        h, w = src.height, src.width
        transform = src.transform
        crs = src.crs
        dem_nodata = src.nodata
        base_profile = {
            "driver": "GTiff", "height": h, "width": w, "count": 1,
            "dtype": "float32", "crs": crs, "transform": transform,
            "nodata": NODATA, "compress": "lzw", "tiled": True,
            "blockxsize": 512, "blockysize": 512, "BIGTIFF": "IF_SAFER",
        }
        print(f"DEM {h}x{w}, nodata={dem_nodata}", flush=True)
        with rasterio.open(slope_path, "w", **base_profile) as dst_slope, \
             rasterio.open(aspect_path, "w", **base_profile) as dst_aspect:
            t0 = time.time()
            for r0 in range(0, h, CHUNK_ROWS):
                r1 = min(h, r0 + CHUNK_ROWS)
                rb0 = max(0, r0 - 1)
                rb1 = min(h, r1 + 1)
                with rasterio.open(dem_path) as src2:
                    block = src2.read(1, window=Window(0, rb0, w, rb1 - rb0)).astype(np.float32)
                if dem_nodata is not None:
                    valid_block = block != dem_nodata
                else:
                    valid_block = np.isfinite(block)
                block = np.where(valid_block, block, 0.0).astype(np.float32)
                gy, gx = np.gradient(block, axis=0), np.gradient(block, axis=1)
                # 只保留目标行；上下各多读 1 行用于中心差分
                top = r0 - rb0
                gy = gy[top:top + (r1 - r0)]
                gx = gx[top:top + (r1 - r0)]
                valid = valid_block[top:top + (r1 - r0)]
                # 每行按纬度换算为米；dx≈111320*cos(lat)，dy≈110540
                rows = np.arange(r0, r1)
                lat = np.deg2rad(transform.f + (rows + 0.5) * transform.e)
                dx = abs(transform.a) * 111320.0 * np.cos(lat)
                dy = abs(transform.e) * 110540.0
                dzdx = gx / dx[:, None]
                dzdy = gy / dy
                slope = np.arctan(np.hypot(dzdx, dzdy)) * (180.0 / np.pi)
                aspect = np.mod(np.arctan2(-dzdx, dzdy) * (180.0 / np.pi), 360.0)
                flat = np.hypot(dzdx, dzdy) < 1e-8
                aspect = np.where(flat, -1.0, aspect)
                out_slope = np.where(valid, slope, NODATA).astype(np.float32)
                out_aspect = np.where(valid, aspect, NODATA).astype(np.float32)
                dst_slope.write(out_slope, 1, window=Window(0, r0, w, r1 - r0))
                dst_aspect.write(out_aspect, 1, window=Window(0, r0, w, r1 - r0))
                if (r0 // CHUNK_ROWS) % 4 == 0:
                    print(f"  rows {r0}-{r1}/{h} ({time.time()-t0:.1f}s)", flush=True)
    print("T1a done", slope_path, aspect_path, flush=True)


if __name__ == "__main__":
    main()
