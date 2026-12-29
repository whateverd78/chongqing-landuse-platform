# -*- coding: utf-8 -*-
"""CLCD 六期（2000/2005/2010/2015/2020/2025）重庆 tif 清洗。

输入：原始数据/CLCD/CLCD_v01_{year}_albert_province.zip（6 个省级 zip，CRC 已通过）
      每个 zip 内含 34 个省级 tif，取 CLCD_v01_{year}_albert_chongqing.tif
处理：解出重庆 tif（Albers 等积圆锥投影，WGS84，30m，uint8，0=背景/NoData，1-9 为九类地物）
      → 最近邻重投影到项目统一网格 EPSG:4490（1 弧秒）→ 按重庆市边界掩膜（界外 0）
输出：../清洗后的数据/CLCD/CLCD_{year}_重庆_30m.tif（保留 CLCD 9 类编码，不重分类）

CLCD 九类编码（Yang & Huang, ESSD 2021）：
  1 耕地  2 森林  3 灌木  4 草地  5 水体  6 冰雪  7 裸地  8 不透水面  9 湿地  0 NoData/背景
"""
from __future__ import annotations

import json
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import geopandas as gpd
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject as warp_reproject
from shapely import make_valid

SCRIPT = Path(__file__).resolve()
DATA_ROOT = SCRIPT.parents[2] / "data"            # .../data
RAW = DATA_ROOT / "原始数据"
OUT = DATA_ROOT / "清洗后的数据"
CLCD_RAW = RAW / "CLCD"
OUT_CLCD = OUT / "CLCD"

BOUNDARY_CANDIDATES = [
    RAW / "重庆市行政区划可视化" / "重庆市行政边界.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市行政区划可视化.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市_市.geojson",
    RAW / "重庆市行政区划可视化.geojson",
]
BOUNDARY_FILE = next((p for p in BOUNDARY_CANDIDATES if p.exists()), BOUNDARY_CANDIDATES[1])

YEARS = ("2000", "2005", "2010", "2015", "2020", "2025")
RES = 1.0 / 3600.0          # 1 弧秒 ≈ 30 m
NODATA = 0                  # CLCD 背景值即 0

CLCD_LEGEND = {
    "0": "NoData/背景", "1": "耕地", "2": "森林", "3": "灌木", "4": "草地",
    "5": "水体", "6": "冰雪", "7": "裸地", "8": "不透水面", "9": "湿地",
}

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
    geom = make_valid(g.geometry.union_all())
    return g, geom


def target_grid(geom):
    minx, miny, maxx, maxy = geom.bounds
    left = int(minx * 3600) / 3600
    top = int(maxy * 3600 + 1) / 3600
    width = int((maxx - left) * 3600) + 1
    height = int((top - miny) * 3600) + 1
    transform = Affine.translation(left, top) * Affine.scale(RES, -RES)
    return transform, width, height


def process_year(year: str, geom, dst_transform, width, height):
    zp = CLCD_RAW / f"CLCD_v01_{year}_albert_province.zip"
    member = f"CLCD_v01_{year}_albert_chongqing.tif"
    if not zp.exists():
        log(f"[CLCD {year}] 缺口：未找到 {zp.name}")
        return None
    dst = np.zeros((height, width), dtype=np.uint8)
    with zipfile.ZipFile(zp) as zf:
        if member not in zf.namelist():
            log(f"[CLCD {year}] 缺口：zip 内无 {member}")
            return None
        with zf.open(member) as fh:
            with rasterio.MemoryFile(fh.read()) as mf:
                with mf.open() as src:
                    log(f"[CLCD {year}] src_crs={src.crs} "
                        f"| shape={src.height}x{src.width} | dtype={src.dtypes[0]} | nodata={src.nodata}")
                    warp_reproject(
                        source=rasterio.band(src, 1), destination=dst,
                        src_transform=src.transform, src_crs=src.crs,
                        dst_transform=dst_transform, dst_crs="EPSG:4490",
                        src_nodata=NODATA, dst_nodata=NODATA,
                        resampling=Resampling.nearest,
                    )
    inside = geometry_mask([geom], out_shape=(height, width), transform=dst_transform, invert=True)
    dst[~inside] = NODATA

    out_path = OUT_CLCD / f"CLCD_{year}_重庆_30m.tif"
    profile = dict(
        driver="GTiff", height=height, width=width, count=1, dtype="uint8",
        crs="EPSG:4490", transform=dst_transform, nodata=NODATA,
        compress="lzw", tiled=True, blockxsize=256, blockysize=256,
        bigtiff="IF_SAFER",
    )
    with rasterio.open(out_path, "w", **profile) as d:
        d.write(dst, 1)

    vals, cnts = np.unique(dst[inside], return_counts=True)
    cls_counts = {str(int(v)): int(c) for v, c in zip(vals, cnts) if v != NODATA}
    valid = int(cnts.sum()) if len(cnts) else 0
    log(f"[CLCD {year}] 输出 {out_path.name} | {width}x{height} | "
        f"界内有效像元 {valid} | 地类值计数={cls_counts}")
    meta = {
        "file": f"CLCD/CLCD_{year}_重庆_30m.tif",
        "type": "raster",
        "crs": "EPSG:4490",
        "resolution_deg": round(RES, 10),
        "shape": [height, width],
        "nodata": NODATA,
        "class_pixel_counts": cls_counts,
        "source": f"CLCD v01 {year}（武汉大学 Yang & Huang，30m，Albers；"
                  f"取自 CLCD_v01_{year}_albert_province.zip 的重庆分省 tif）",
        "processing": "解出重庆分省 tif → 最近邻重投影到 EPSG:4490（1弧秒）→ 按重庆市边界掩膜（界外 0）；保留 CLCD 9 类编码",
    }
    return meta


def main() -> None:
    t0 = time.time()
    log("=" * 70)
    log("CLCD 清洗开始 " + time.strftime("%Y-%m-%d %H:%M:%S"))
    OUT_CLCD.mkdir(parents=True, exist_ok=True)
    g, geom = load_boundary()
    log(f"[边界] {BOUNDARY_FILE.name} | bounds={tuple(round(v, 4) for v in geom.bounds)}")
    dst_transform, width, height = target_grid(geom)
    log(f"[网格] EPSG:4490 | 1弧秒 | {width}x{height} | 起点 ({dst_transform.c:.4f},{dst_transform.f:.4f})")

    metas = []
    for year in YEARS:
        m = process_year(year, geom, dst_transform, width, height)
        if m:
            metas.append(m)

    # 追加写入 manifest.json（合并进 clean_all.py 的 outputs，不改动其余字段）
    manifest_path = OUT / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing = {o["file"] for o in manifest.get("outputs", [])}
        for m in metas:
            if m["file"] not in existing:
                manifest.setdefault("outputs", []).append(m)
        manifest["clcd_class_legend"] = CLCD_LEGEND
        manifest["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        log("[manifest] 已合并 CLCD 产物元数据")

    log("=" * 70)
    log(f"CLCD 清洗完成，用时 {time.time() - t0:.1f}s")
    print("CLCD_MANIFEST_UPDATED:", bool(metas))


if __name__ == "__main__":
    main()
