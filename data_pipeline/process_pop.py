# -*- coding: utf-8 -*-
"""长江经济带 100m 人口密度（2000/2005/2010/2015/2020）清洗。

输入：原始数据/长江经济带 100m 人口密度/{year}/长江经济带100m分辨率人口密度栅格数据集（{year}年）.part*.rar
      （Rar5 分卷，2000/2005/2010/2015 为 2 卷，2020 为 3 卷；内为 {year}_Yz_City.tif / 2015Yz_City.tif，
       EPSG:4326，0.0008333°≈100m，float32，nodata -3.4028e38，来源 WorldPop 提取）
处理：7z 合并解压 → 按重庆 bbox 窗口读取 → 重投影到 EPSG:4490（0.0008333°≈100m）→ 按重庆市边界掩膜（界外 -9999）
输出：../清洗后的数据/人口密度/人口密度_{year}_重庆_100m.tif

注意：2015 年 tif 文件名为 2015Yz_City.tif（无下划线）；2025 年不在该数据集范围（缺口）。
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
POP_RAW = RAW / "长江经济带 100m 人口密度"
OUT_POP = OUT / "人口密度"

BOUNDARY_CANDIDATES = [
    RAW / "重庆市行政区划可视化" / "重庆市行政边界.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市行政区划可视化.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市_市.geojson",
    RAW / "重庆市行政区划可视化.geojson",
]
BOUNDARY_FILE = next((p for p in BOUNDARY_CANDIDATES if p.exists()), BOUNDARY_CANDIDATES[1])

SEVENZIP = Path(r"C:\Program Files\NVIDIA Corporation\NVIDIA App\7z.exe")

YEARS = ("2000", "2005", "2010", "2015", "2020")
RES_100M = 0.0008333333333333334   # 3 弧秒 ≈ 100 m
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


def find_tif(year: str) -> Path:
    """返回已解压 tif；未解压则用 7z 合并解压。"""
    ext_root = POP_RAW / "_extracted" / year
    hits = sorted(ext_root.rglob("*.tif")) if ext_root.exists() else []
    if hits:
        return hits[0]
    part1 = sorted((POP_RAW / year).glob("*.part1.rar"))
    if not part1:
        raise FileNotFoundError(f"缺口：{year} 无 part1.rar")
    if not SEVENZIP.exists():
        raise FileNotFoundError("未找到 7z.exe（NVIDIA App 目录）")
    ext_root.mkdir(parents=True, exist_ok=True)
    log(f"[人口 {year}] 解压 {part1[0].name}（自动合并分卷）...")
    subprocess.run([str(SEVENZIP), "x", str(part1[0]), f"-o{ext_root}", "-y"],
                   check=True, capture_output=True)
    hits = sorted(ext_root.rglob("*.tif"))
    if not hits:
        raise FileNotFoundError(f"{year} 解压后未找到 tif")
    return hits[0]


def target_grid(geom):
    minx, miny, maxx, maxy = geom.bounds
    inv = 1200.0   # 1/RES_100M
    left = int(minx * inv) / inv
    top = int(maxy * inv + 1) / inv
    width = int((maxx - left) * inv) + 1
    height = int((top - miny) * inv) + 1
    return Affine.translation(left, top) * Affine.scale(RES_100M, -RES_100M), width, height


def process_year(year: str, geom):
    tif = find_tif(year)
    dst_transform, width, height = target_grid(geom)
    dst = np.full((height, width), NODATA, dtype=np.float32)
    with rasterio.open(tif) as src:
        log(f"[人口 {year}] {tif.name} | crs={src.crs} | shape={src.height}x{src.width} | "
            f"dtype={src.dtypes[0]} | res={src.res}")
        minx, miny, maxx, maxy = geom.bounds
        pad = 0.02
        win = rasterio.windows.from_bounds(minx - pad, miny - pad, maxx + pad, maxy + pad,
                                           src.transform)
        win = win.intersection(rasterio.windows.Window(0, 0, src.width, src.height)).round_lengths()
        arr = src.read(1, window=win)
        warp_reproject(
            source=arr, destination=dst,
            src_transform=src.window_transform(win), src_crs=src.crs,
            dst_transform=dst_transform, dst_crs="EPSG:4490",
            src_nodata=src.nodata, dst_nodata=NODATA,
            resampling=Resampling.bilinear,
        )
        del arr
    inside = geometry_mask([geom], out_shape=(height, width), transform=dst_transform, invert=True)
    dst[~inside] = NODATA

    out_path = OUT_POP / f"人口密度_{year}_重庆_100m.tif"
    profile = dict(
        driver="GTiff", height=height, width=width, count=1, dtype="float32",
        crs="EPSG:4490", transform=dst_transform, nodata=NODATA,
        compress="lzw", tiled=True, blockxsize=256, blockysize=256,
        bigtiff="IF_SAFER",
    )
    with rasterio.open(out_path, "w", **profile) as d:
        d.write(dst, 1)

    valid = dst[dst != NODATA]
    stats = {
        "min": float(valid.min()) if valid.size else None,
        "max": float(valid.max()) if valid.size else None,
        "mean": float(valid.mean()) if valid.size else None,
        "valid_pixels": int(valid.size),
    }
    log(f"[人口 {year}] 输出 {out_path.name} | {width}x{height} | "
        f"界内有效像元 {stats['valid_pixels']} | min={stats['min']} max={stats['max']} mean={stats['mean']}")
    meta = {
        "file": f"人口密度/人口密度_{year}_重庆_100m.tif",
        "type": "raster",
        "crs": "EPSG:4490",
        "resolution_deg": round(RES_100M, 12),
        "shape": [height, width],
        "nodata": NODATA,
        "stats": stats,
        "source": f"国家地球系统科学数据中心 长江经济带100m分辨率人口密度栅格数据集（2000-2020年）{year} 年"
                  f"（原始数据/长江经济带 100m 人口密度/{year}/，Rar5 分卷，EPSG:4326，100m，float32，"
                  f"WorldPop 人口数提取）",
        "processing": "7z 合并解压 → 重庆 bbox 窗口读取 → 双线性重投影到 EPSG:4490（0.0008333°≈100m）→ 按重庆市边界掩膜（界外 -9999）",
    }
    return meta


def main() -> None:
    t0 = time.time()
    log("=" * 70)
    log("人口密度清洗开始 " + time.strftime("%Y-%m-%d %H:%M:%S"))
    OUT_POP.mkdir(parents=True, exist_ok=True)
    g, geom = load_boundary()
    log(f"[边界] {BOUNDARY_FILE.name} | bounds={tuple(round(v, 4) for v in geom.bounds)}")

    metas = []
    for year in YEARS:
        try:
            metas.append(process_year(year, geom))
        except Exception as e:  # noqa: BLE001
            log(f"[人口 {year}] 失败：{type(e).__name__}: {e}")

    manifest_path = OUT / "manifest.json"
    if manifest_path.exists() and metas:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing = {o["file"] for o in manifest.get("outputs", [])}
        for m in metas:
            if m["file"] not in existing:
                manifest.setdefault("outputs", []).append(m)
        manifest["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        log("[manifest] 已合并人口密度产物元数据")

    log("=" * 70)
    log(f"人口密度清洗完成，用时 {time.time() - t0:.1f}s")
    print("POP_MANIFEST_UPDATED:", bool(metas))


if __name__ == "__main__":
    main()
