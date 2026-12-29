# -*- coding: utf-8 -*-
"""中国 GDP 空间分布公里网格数据集（2000/2005/2010/2015/2020）转 GeoTIFF。

输入：原始数据/中国GDP空间分布公里网格数据集/数据GDP{year}年.rar
      （ArcInfo GRID：gdp{year}/w001001.adf + info/，Albers Krasovsky，1km，float32，
       单位 万元/km²（当年价），nodata -3.4028e38）
处理：用 7z 解压（若 _extracted 已有则直接读）→ rasterio(AIG) 读取 →
      最近邻重投影到 EPSG:4490（0.00833333°≈1km）→ 按重庆市边界掩膜（界外 -9999）
输出：../清洗后的数据/GDP/GDP_{year}_重庆_1km.tif

注意：本系列为 RESDC 实测 GDP 网格（当年价）；与 ScienceDB SSP2 2025 投影（2020 年价）口径不同，
      比较时须注明。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import geopandas as gpd
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject as warp_reproject
from shapely import make_valid

SCRIPT = Path(__file__).resolve()
DATA_ROOT = SCRIPT.parents[2] / "data"
RAW = DATA_ROOT / "原始数据"
OUT = DATA_ROOT / "清洗后的数据"
GDP_RAW = RAW / "中国GDP空间分布公里网格数据集"
OUT_GDP = OUT / "GDP"

BOUNDARY_CANDIDATES = [
    RAW / "重庆市行政区划可视化" / "重庆市行政边界.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市行政区划可视化.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市_市.geojson",
    RAW / "重庆市行政区划可视化.geojson",
]
BOUNDARY_FILE = next((p for p in BOUNDARY_CANDIDATES if p.exists()), BOUNDARY_CANDIDATES[1])

SEVENZIP = Path(r"C:\Program Files\NVIDIA Corporation\NVIDIA App\7z.exe")

YEARS = ("2000", "2005", "2010", "2015", "2020")
RES_1KM = 1.0 / 120.0        # 0.00833333° ≈ 1 km（与 RESDC 公里网格一致）
NODATA = -9999

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

LOG: list[str] = []


def log(msg: str = "") -> None:
    print(msg, flush=True)
    LOG.append(str(msg))


def load_boundary():
    g = gpd.read_file(BOUNDARY_FILE)
    if g.crs is None:
        g = g.set_crs("EPSG:4490")
    else:
        g = g.to_crs("EPSG:4490")
    g["geometry"] = g.geometry.make_valid()
    return g, make_valid(g.geometry.union_all())


def extract_grid(year: str) -> Path:
    """返回解压后的 grid 目录（含 prj/info），优先复用 _extracted。"""
    ext_root = GDP_RAW / "_extracted"
    grid_dir = ext_root / f"数据GDP{year}年" / f"gdp{year}"
    if (grid_dir / "w001001.adf").exists():
        return grid_dir
    rar = GDP_RAW / f"数据GDP{year}年.rar"
    if not rar.exists():
        raise FileNotFoundError(f"缺口：{rar.name} 不存在")
    if not SEVENZIP.exists():
        raise FileNotFoundError("未找到 7z.exe（NVIDIA App 目录）")
    ext_root.mkdir(parents=True, exist_ok=True)
    log(f"[GDP {year}] 解压 {rar.name} ...")
    subprocess.run([str(SEVENZIP), "x", str(rar), f"-o{ext_root}", "-y"],
                   check=True, capture_output=True)
    return grid_dir


def process_year(year: str, geom):
    grid_dir = extract_grid(year)
    dst_transform, width, height = target_grid(geom)
    dst = np.full((height, width), NODATA, dtype=np.float32)
    with rasterio.open(grid_dir) as src:
        log(f"[GDP {year}] src_crs={src.crs} | shape={src.height}x{src.width} | "
            f"dtype={src.dtypes[0]} | nodata={src.nodata} | res={src.res}")
        warp_reproject(
            source=rasterio.band(src, 1), destination=dst,
            src_transform=src.transform, src_crs=src.crs,
            dst_transform=dst_transform, dst_crs="EPSG:4490",
            src_nodata=src.nodata, dst_nodata=NODATA,
            resampling=Resampling.nearest,
        )
    inside = geometry_mask([geom], out_shape=(height, width), transform=dst_transform, invert=True)
    dst[~inside] = NODATA

    out_path = OUT_GDP / f"GDP_{year}_重庆_1km.tif"
    profile = dict(
        driver="GTiff", height=height, width=width, count=1, dtype="float32",
        crs="EPSG:4490", transform=dst_transform, nodata=NODATA,
        compress="lzw", tiled=True, blockxsize=256, blockysize=256,
        bigtiff="IF_SAFER",
    )
    with rasterio.open(out_path, "w", **profile) as d:
        d.write(dst, 1)

    valid = dst[inside]
    valid = valid[valid != NODATA]
    stats = {
        "min": float(valid.min()) if valid.size else None,
        "max": float(valid.max()) if valid.size else None,
        "sum_wan_yuan": float(valid.sum()) if valid.size else None,
        "valid_pixels": int(valid.size),
    }
    log(f"[GDP {year}] 输出 {out_path.name} | {width}x{height} | "
        f"界内有效像元 {stats['valid_pixels']} | min={stats['min']} max={stats['max']} "
        f"| 合计 {stats['sum_wan_yuan']:.1f} 万元")
    meta = {
        "file": f"GDP/GDP_{year}_重庆_1km.tif",
        "type": "raster",
        "crs": "EPSG:4490",
        "resolution_deg": round(RES_1KM, 10),
        "shape": [height, width],
        "nodata": NODATA,
        "stats": stats,
        "source": f"RESDC 中国GDP空间分布公里网格数据集 {year} 年"
                  f"（原始数据/中国GDP空间分布公里网格数据集/数据GDP{year}年.rar，"
                  f"ArcInfo GRID，Albers Krasovsky，1km，float32，万元/km² 当年价）",
        "processing": "7z 解压 → rasterio(AIG) 读取 → 最近邻重投影到 EPSG:4490（0.00833333°≈1km）→ 按重庆市边界掩膜（界外 -9999）",
    }
    return meta


def target_grid(geom):
    minx, miny, maxx, maxy = geom.bounds
    left = int(minx * 120) / 120
    top = int(maxy * 120 + 1) / 120
    width = int((maxx - left) * 120) + 1
    height = int((top - miny) * 120) + 1
    return Affine.translation(left, top) * Affine.scale(RES_1KM, -RES_1KM), width, height


def main() -> None:
    t0 = time.time()
    log("=" * 70)
    log("GDP 网格转 GeoTIFF 开始 " + time.strftime("%Y-%m-%d %H:%M:%S"))
    OUT_GDP.mkdir(parents=True, exist_ok=True)
    g, geom = load_boundary()
    log(f"[边界] {BOUNDARY_FILE.name} | bounds={tuple(round(v, 4) for v in geom.bounds)}")

    metas = []
    for year in YEARS:
        try:
            metas.append(process_year(year, geom))
        except Exception as e:  # noqa: BLE001
            log(f"[GDP {year}] 失败：{type(e).__name__}: {e}")

    manifest_path = OUT / "manifest.json"
    if manifest_path.exists() and metas:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing = {o["file"] for o in manifest.get("outputs", [])}
        for m in metas:
            if m["file"] not in existing:
                manifest.setdefault("outputs", []).append(m)
        manifest["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        log("[manifest] 已合并 GDP 产物元数据")

    log("=" * 70)
    log(f"GDP 转换完成，用时 {time.time() - t0:.1f}s")
    print("GDP_MANIFEST_UPDATED:", bool(metas))


if __name__ == "__main__":
    main()
