# -*- coding: utf-8 -*-
"""DEM 拼接：解压 + 镶嵌 30 幅 ASTER GDEM v3 分幅 zip → ``cq_dem_30m.tif``。

流程：
1. 校验原始 DEM 目录（config ``paths.dem_dir``）存在；
2. 逐个解压 zip（只取其中的 GeoTIFF 高程栅格）；
3. ``rasterio.merge`` 镶嵌为单一 DEM；
4. 重投影到 CGCS2000 地理坐标 EPSG:4490（栅格存储基准）后写盘。

输入缺失即退出，绝不生成假高程。
"""
from __future__ import annotations

import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import rasterio
from rasterio.merge import merge
from rasterio.transform import array_bounds
from rasterio.warp import Resampling, calculate_default_transform, reproject

from common.io import CRS_GEO, ensure_dir, load_config, require_dir

# 解压时只提取这些后缀的栅格，避免把说明文档等无关文件卷入镶嵌
RASTER_SUFFIXES = (".tif", ".tiff", ".img", ".hgt")


def _extract_raster_files(zip_path: Path, out_dir: Path) -> list[Path]:
    """解压单个 zip，返回其中栅格文件路径列表（安全解压，防目录穿越）。"""
    extracted: list[Path] = []
    out_root = out_dir.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.namelist():
            target = (out_dir / member).resolve()
            # 防 zip 目录穿越
            if not str(target).startswith(str(out_root)):
                raise SystemExit(f"数据缺口：{zip_path} 内含非法路径 {member}，已中止")
            if not member.lower().endswith(RASTER_SUFFIXES):
                continue
            zf.extract(member, out_dir)
            extracted.append(target)
    return extracted


def main() -> None:
    cfg = load_config()
    dem_dir = require_dir(cfg["paths"]["dem_dir"], "30 幅 ASTER GDEM v3 分幅 zip")
    out_path = Path(cfg["paths"]["dem_mosaic"])

    # 1. 定位 zip
    zips = sorted(dem_dir.glob("*.zip"))
    if not zips:
        raise SystemExit(
            f"数据缺口：需要 {dem_dir} 下存在 *.zip 分幅压缩包，获取方式见 docs/01_数据下载指南.md"
        )
    print(f"发现 {len(zips)} 个分幅 zip，开始解压……")

    # 2. 解压到临时目录
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        tiles: list[Path] = []
        for zp in zips:
            tiles.extend(_extract_raster_files(zp, tmp_dir))
        if not tiles:
            raise SystemExit(
                f"数据缺口：需要 {dem_dir} 的 zip 内含高程栅格，获取方式见 docs/01_数据下载指南.md"
            )

        # 3. 镶嵌（方法 average，重叠区取均值）
        srcs = [rasterio.open(t) for t in tiles]
        try:
            mosaic, out_transform = merge(srcs, method="first", resampling=Resampling.average)
            src_crs = srcs[0].crs
        finally:
            for s in srcs:
                s.close()

        # 4. 重投影到 EPSG:4490（栅格存储基准）
        dst_crs = CRS_GEO
        transform, width, height = calculate_default_transform(
            src_crs, dst_crs, mosaic.shape[2], mosaic.shape[1],
            *array_bounds(mosaic.shape[1], mosaic.shape[2], out_transform),
        )
        ensure_dir(out_path.parent)
        profile = {
            "driver": "GTiff",
            "height": height,
            "width": width,
            "count": 1,
            "dtype": mosaic.dtype,
            "crs": dst_crs,
            "transform": transform,
            "nodata": None,
            "compress": "lzw",
        }
        with rasterio.open(out_path, "w", **profile) as dst:
            reproject(
                source=mosaic[0],
                destination=rasterio.band(dst, 1),
                src_transform=out_transform,
                src_crs=src_crs,
                dst_transform=transform,
                dst_crs=dst_crs,
                resampling=Resampling.bilinear,
            )

    print(f"DEM 拼接完成：{out_path}")


if __name__ == "__main__":
    main()
