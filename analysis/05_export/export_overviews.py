# -*- coding: utf-8 -*-
"""无 GeoServer 回退：六期 Landsat 真彩色概览 PNG + 元数据 + 参考地类统计 + 边界 GeoJSON。

背景：本机 Docker 服务未运行时，PostGIS/GeoServer 不可用；前端「一张图」改用
OpenLayers ImageStatic 直接叠放本脚本生成的 PNG 概览，即可浏览六期真实影像。

产物（全部可复现、可删除后重生成）：
- backend/app/static/overviews/landuse_{year}.png   六期真彩色 PNG（百分位拉伸）
- backend/app/static/overviews/overviews.json       元数据（year/url/extent/width/height，
                                                    含 EPSG:4490 与 EPSG:3857 两套范围）
- backend/app/static/stats/landcover_stats.json     参考地类六类统计（GlobeLand30
                                                    2000/2010/2020；CLCD 清洗产物就位后自动纳入）
- backend/app/static/geodata/重庆市_38区县.geojson   38 区县边界（EPSG:4326，供前端矢量叠加）
- frontend/public/data/重庆市_38区县.geojson         同上副本（供前端静态引用）

用法：
    python analysis/05_export/export_overviews.py [--width 1400] [--skip-png]

数据来源：data/清洗后的数据/（真实清洗产物，绝不编造）。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# 路径引导：本文件位于 <主程序>/analysis/05_export/
_THIS = Path(__file__).resolve()
_ANALYSIS_DIR = _THIS.parents[1]
_MAIN_ROOT = _THIS.parents[2]
for _p in (_ANALYSIS_DIR, _MAIN_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from common.io import EPOCHS, load_config, require  # noqa: E402
from common.landcover import (  # noqa: E402
    RECLASS_CLCD_TO_SIX,
    RECLASS_GLC_TO_SIX,
    build_stats_payload,
    compute_raster_stats,
    write_stats_json,
)

# 真彩色波段组合：Landsat band1=blue, band2=green, band3=red
RGB_BAND_INDEXES = {"red": 3, "green": 2, "blue": 1}
NODATA_LANDSAT = -9999
PERCENTILE_LO, PERCENTILE_HI = 2.0, 98.0


# ---------------------------------------------------------------------------
# 概览 PNG
# ---------------------------------------------------------------------------
def _stretch_band(arr, valid_mask, lo, hi):
    """线性拉伸到 0-255；无效像元（nodata）置 0（黑色，如实保留空洞）。"""
    import numpy as np

    p2, p98 = np.percentile(arr[valid_mask], (lo, hi))
    span = max(p98 - p2, 1.0)
    out = np.clip((arr.astype(np.float32) - p2) / span * 255.0, 0.0, 255.0)
    out = np.where(valid_mask, out, 0.0).astype(np.uint8)
    return out, float(p2), float(p98)


def _to_3857_extent(left, bottom, right, top):
    """EPSG:4490 矩形四角 → EPSG:3857 范围（Mercator 下纬线水平、经线垂直，仍为矩形）。"""
    from pyproj import Transformer

    tf = Transformer.from_crs("EPSG:4490", "EPSG:3857", always_xy=True)
    x1, y1 = tf.transform(left, bottom)
    x2, y2 = tf.transform(right, top)
    return [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]


def make_overview_png(tif_path: Path, out_png: Path, target_width: int) -> dict:
    """读 6 波段 Landsat 合成 tif，抽稀后生成真彩色 PNG，返回元数据 dict。"""
    import numpy as np
    import rasterio
    from PIL import Image
    from rasterio.enums import Resampling

    require(tif_path, "Landsat 六期年度合成（清洗后的数据/Landsat/）")
    with rasterio.open(tif_path) as src:
        out_h = max(1, round(target_width * src.height / src.width))
        bands = {}
        for name, idx in RGB_BAND_INDEXES.items():
            bands[name] = src.read(
                idx,
                out_shape=(out_h, target_width),
                resampling=Resampling.average,
            )
        bounds = src.bounds
        top_left = [src.bounds.left, src.bounds.top]
        left, bottom, right, top = (
            bounds.left, bounds.bottom, bounds.right, bounds.top,
        )
        height, width = out_h, target_width
        dx = (right - left) / width
        dy = (top - bottom) / height

    valid = np.ones((out_h, target_width), dtype=bool)
    for name in RGB_BAND_INDEXES:
        valid &= bands[name] != NODATA_LANDSAT
        valid &= np.isfinite(bands[name].astype(np.float32))
    if int(valid.sum()) == 0:
        raise SystemExit(f"数据缺口：{tif_path} 无有效像元，无法生成概览")

    rgb = []
    stretch_info = {}
    for name in ("red", "green", "blue"):
        ch, p2, p98 = _stretch_band(bands[name], valid, PERCENTILE_LO, PERCENTILE_HI)
        rgb.append(ch)
        stretch_info[name] = {"p2": round(p2, 1), "p98": round(p98, 1)}
    img = np.stack(rgb, axis=-1)

    out_png.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img, mode="RGB").save(out_png, format="PNG", optimize=True)

    return {
        "year": int(tif_path.name.split("_")[1]),
        "url": f"/static/overviews/{out_png.name}",
        "width": width,
        "height": height,
        "top_left": [round(top_left[0], 7), round(top_left[1], 7)],
        "resolution": [round(dx, 9), round(-dy, 9)],  # [dx, dy>0] 像元高
        "extent4490": [round(left, 7), round(bottom, 7), round(right, 7), round(top, 7)],
        "extent3857": [round(v, 2) for v in _to_3857_extent(left, bottom, right, top)],
        "source_file": str(tif_path),
        "file_size": out_png.stat().st_size,
        "stretch": {"method": f"percentile {PERCENTILE_LO:.0f}%-{PERCENTILE_HI:.0f}%", **stretch_info},
    }


# ---------------------------------------------------------------------------
# 参考地类统计
# ---------------------------------------------------------------------------
def collect_epoch_files(cleaned_root: Path) -> dict[int, tuple[Path, dict, str]]:
    """收集可用于六类统计的参考地类栅格：优先 CLCD 清洗产物，缺则 GlobeLand30。"""
    files: dict[int, tuple[Path, dict, str]] = {}
    clcd_dir = cleaned_root / "CLCD"
    globe_dir = cleaned_root / "地表覆盖"
    for year in EPOCHS:
        clcd_candidates = sorted(clcd_dir.glob(f"*{year}*.tif")) if clcd_dir.exists() else []
        if clcd_candidates:
            files[year] = (
                clcd_candidates[0], RECLASS_CLCD_TO_SIX, f"CLCD_{year}（清洗产物）",
            )
            continue
        g = globe_dir / f"GlobeLand30_{year}_重庆_30m.tif"
        if g.exists():
            files[year] = (g, RECLASS_GLC_TO_SIX, f"GlobeLand30_{year}（参考地类）")
    return files


def build_stats(cleaned_root: Path) -> dict:
    epoch_files = collect_epoch_files(cleaned_root)
    epochs = []
    for year in EPOCHS:
        if year not in epoch_files:
            continue
        tif, reclass, label = epoch_files[year]
        require(tif, label)
        epochs.append(compute_raster_stats(tif, reclass, year, label))
    return build_stats_payload(epochs)


# ---------------------------------------------------------------------------
# 边界 GeoJSON
# ---------------------------------------------------------------------------
def export_boundary(cleaned_root: Path, out_paths: list[Path]) -> list[Path]:
    """38 区县边界 gpkg → EPSG:4326 GeoJSON（前端叠加用，可视化级精度）。"""
    import geopandas as gpd

    gpkg = cleaned_root / "行政边界" / "重庆市_38区县.gpkg"
    require(gpkg, "38 区县边界（清洗后的数据/行政边界/）")
    gdf = gpd.read_file(gpkg)
    gdf = gdf.to_crs("EPSG:4326")
    written = []
    for out in out_paths:
        out.parent.mkdir(parents=True, exist_ok=True)
        gdf.to_file(out, driver="GeoJSON", encoding="utf-8")
        written.append(out)
    return written


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description="生成无 GeoServer 回退所需的概览 PNG 与统计缓存")
    ap.add_argument("--width", type=int, default=1400, help="概览 PNG 宽度（默认 1400）")
    ap.add_argument("--skip-png", action="store_true", help="跳过 PNG 生成（只刷新统计与边界）")
    args = ap.parse_args()

    cfg = load_config()
    cleaned_root = Path(cfg["paths"]["cleaned_root"])
    if not cleaned_root.exists():
        raise SystemExit(f"数据缺口：清洗后的数据目录不存在 {cleaned_root}")

    static_dir = _MAIN_ROOT / "backend" / "app" / "static"
    ov_dir = static_dir / "overviews"
    stats_dir = static_dir / "stats"
    geo_dir = static_dir / "geodata"
    public_data = _MAIN_ROOT / "frontend" / "public" / "data"

    # 1. 六期真彩色概览
    items = []
    if not args.skip_png:
        landsat_dir = cleaned_root / "Landsat"
        for year in EPOCHS:
            tif = landsat_dir / f"Landsat_{year}_重庆_30m.tif"
            png = ov_dir / f"landuse_{year}.png"
            meta = make_overview_png(tif, png, args.width)
            items.append(meta)
            print(f"[overview] {year}: {png.name} ({meta['width']}x{meta['height']}, "
                  f"{meta['file_size'] / 1e6:.2f} MB)")
        overviews_payload = {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "crs": "EPSG:4490",
            "note": (
                "PNG 按 EPSG:4490 统一网格（1 弧秒≈30m）抽稀生成；extent3857 为四角经 "
                "Web Mercator 换算后的范围，供前端 ImageStatic 直接叠放（近似矩形）。"
            ),
            "source": "Landsat 六期年度合成（Microsoft Planetary Computer, USGS Collection 2 L2）",
            "items": items,
        }
        (ov_dir / "overviews.json").write_text(
            json.dumps(overviews_payload, ensure_ascii=False, indent=2), encoding="utf-8",
        )
        print(f"[meta] overviews.json：{len(items)} 期")

    # 2. 参考地类统计缓存
    stats_payload = build_stats(cleaned_root)
    stats_path = write_stats_json(stats_dir / "landcover_stats.json", stats_payload)
    print(f"[stats] {stats_path}：{len(stats_payload['epochs'])} 期 "
          f"({', '.join(str(e['year']) for e in stats_payload['epochs'])})")

    # 3. 38 区县边界 GeoJSON（后端静态 + 前端 public 双份）
    boundary_out = export_boundary(
        cleaned_root,
        [geo_dir / "重庆市_38区县.geojson", public_data / "重庆市_38区县.geojson"],
    )
    for p in boundary_out:
        print(f"[boundary] {p} ({p.stat().st_size / 1e6:.2f} MB)")

    print("完成。前端 /api/overviews 与 /api/stats 将读取以上产物。")


if __name__ == "__main__":
    main()
