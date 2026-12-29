# -*- coding: utf-8 -*-
"""导出全部清洗数据的可视化图层（PNG + 元数据 + 六类图例），供“一张图”多图层切换。

数据来源：data/清洗后的数据（真实数据，零编造）。
输出：代码/主程序/backend/app/static/layers/*.png + catalog.json；旧 overviews 保留兼容。
用法：python analysis/05_export/export_layers.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

_THIS = Path(__file__).resolve()
_ANALYSIS_DIR = _THIS.parents[1]
_MAIN_ROOT = _THIS.parents[2]
for _p in (_ANALYSIS_DIR, _MAIN_ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
import rasterio
from rasterio.enums import Resampling
from PIL import Image
from pyproj import Transformer
import geopandas as gpd

CLEAN = _MAIN_ROOT.parent / "data" / "清洗后的数据"
OUT = _MAIN_ROOT / "backend" / "app" / "static" / "layers"
OUT.mkdir(parents=True, exist_ok=True)
WIDTH = 1400
CLASS_COLORS = {
    10: "#FDE9A9", 20: "#1A9850", 30: "#A6D96A",
    40: "#2166AC", 50: "#D73027", 60: "#BDBDBD",
}
CLASS_NAMES = {10: "耕地", 20: "林地", 30: "草地", 40: "水域", 50: "建设用地", 60: "未利用地"}
CLCD_RECLASS = {1: 10, 2: 20, 3: 20, 4: 30, 5: 40, 6: 60, 7: 60, 8: 50, 9: 40}
GLC_RECLASS = {10: 10, 20: 20, 30: 30, 40: 30, 50: 40, 60: 40, 70: 30, 80: 50, 90: 60, 100: 60}
BLUES = ["#F7FBFF", "#DEEBF7", "#9ECAE1", "#4292C6", "#08519C", "#08306B"]
TERRAIN = ["#2C7BB6", "#7FCDBB", "#C7E9B4", "#FFFFBF"]
RECORD_URLS = {
    "clcd": "https://doi.org/10.5281/zenodo.18180184",
    "globe": "http://www.globallandcover.com/",
    "landsat": "https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2",
    "dem": "https://lpdaac.usgs.gov/products/astgtmv003/",
    "pop": "https://www.geodata.cn/main/face_science_detail?guid=179778756881034",
    "gdp": "https://www.resdc.cn/DOI/DOI.aspx?DOIid=33",
    "gdp_proj": "https://doi.org/10.57760/sciencedb.01683",
    "osm": "https://download.geofabrik.de/asia/china/chongqing/",
    "osm_roads": "https://download.geofabrik.de/asia/china/chongqing/",
    "osm_poi": "https://download.geofabrik.de/asia/china/chongqing/",
    "osm_places": "https://download.geofabrik.de/asia/china/chongqing/",
    "osm_waterways": "https://download.geofabrik.de/asia/china/chongqing/",
}


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def extent_3857(left, bottom, right, top):
    tf = Transformer.from_crs("EPSG:4490", "EPSG:3857", always_xy=True)
    x1, y1 = tf.transform(left, bottom)
    x2, y2 = tf.transform(right, top)
    return [round(min(x1, x2), 2), round(min(y1, y2), 2), round(max(x1, x2), 2), round(max(y1, y2), 2)]


def meta_item(tif: Path, png: Path, group: str, year, label: str, legend, source: str, note: str = "", unit: str = ""):
    with rasterio.open(tif) as src:
        b = src.bounds
        w, h = Image.open(png).size
    dx = (b.right - b.left) / w
    dy = (b.top - b.bottom) / h
    return {
        "id": png.stem, "group": group, "year": year, "label": label,
        "url": f"/static/layers/{png.name}", "width": w, "height": h,
        "top_left": [round(b.left, 7), round(b.top, 7)],
        "resolution": [round(dx, 9), round(-dy, 9)],
        "extent4490": [round(b.left, 7), round(b.bottom, 7), round(b.right, 7), round(b.top, 7)],
        "extent3857": extent_3857(b.left, b.bottom, b.right, b.top),
        "source": source, "note": note, "unit": unit, "legend": legend,
    }


def class_png(tif: Path, out: Path, reclass: dict[int, int]):
    with rasterio.open(tif) as src:
        h = max(1, round(WIDTH * src.height / src.width))
        arr = src.read(1, out_shape=(h, WIDTH), resampling=Resampling.nearest)
    rgba = np.zeros((h, WIDTH, 4), dtype=np.uint8)
    valid = arr > 0
    for src_code, six in reclass.items():
        m = valid & (arr == src_code)
        rgba[m, :3] = hex_rgb(CLASS_COLORS[six])
        rgba[m, 3] = 255
    Image.fromarray(rgba, "RGBA").save(out, optimize=True)


def ramp(v, lo, hi, anchors):
    t = np.clip((v - lo) / max(hi - lo, 1e-9), 0, 1)
    cols = [hex_rgb(c) for c in anchors]
    out = np.zeros((v.shape[0], v.shape[1], 3), dtype=np.float32)
    for i in range(3):
        out[..., i] = np.interp(t, np.linspace(0, 1, len(cols)), [c[i] for c in cols])
    return out.astype(np.uint8)


def continuous_png(tif: Path, out: Path, log=False):
    with rasterio.open(tif) as src:
        h = max(1, round(WIDTH * src.height / src.width))
        arr = src.read(1, out_shape=(h, WIDTH), resampling=Resampling.bilinear).astype(np.float32)
        nodata = src.nodata
        valid = np.isfinite(arr)
        if nodata is not None:
            valid &= arr != nodata
        valid &= arr > 0
    vals = np.where(valid, arr, 0)
    if log:
        vals = np.log1p(vals)
    lo, hi = np.percentile(vals[valid], (2, 98))
    rgb = ramp(vals, lo, hi, BLUES)
    rgba = np.dstack([rgb, np.where(valid, 255, 0).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(out, optimize=True)


def dem_png(tif: Path, out: Path):
    with rasterio.open(tif) as src:
        h = max(1, round(WIDTH * src.height / src.width))
        arr = src.read(1, out_shape=(h, WIDTH), resampling=Resampling.bilinear).astype(np.float32)
        b = src.bounds
    valid = np.isfinite(arr) & (arr != -9999)
    z = np.where(valid, arr, np.nan)
    gy, gx = np.gradient(z)
    dx = (b.right - b.left) / WIDTH
    dy = (b.top - b.bottom) / h
    # 大约按米计；坡度不需要绝对精确，仅用于晕渲
    gx = gx / (dx * 111320.0 * np.cos(np.deg2rad(30.0)))
    gy = gy / (dy * 110540.0)
    slope = np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    az = np.deg2rad(315.0); alt = np.deg2rad(45.0)
    shade = np.sin(alt) * np.cos(slope) + np.cos(alt) * np.sin(slope) * np.cos(az - aspect)
    shade = np.clip((shade + 1) / 2, 0, 1)
    lo, hi = np.nanpercentile(z, (2, 98))
    rgb = ramp(np.nan_to_num(z, nan=lo), lo, hi, TERRAIN).astype(np.float32)
    rgb *= (0.55 + 0.45 * shade[..., None])
    rgba = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), np.where(valid, 255, 0).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(out, optimize=True)


_RGB_CACHE = {}

def _read_rgb_year(y: int):
    if y in _RGB_CACHE:
        return _RGB_CACHE[y]
    path = CLEAN / "Landsat" / f"Landsat_{y}_重庆_30m.tif"
    with rasterio.open(path) as src:
        h = max(1, round(WIDTH * src.height / src.width))
        r = src.read(3, out_shape=(h, WIDTH), resampling=Resampling.nearest).astype(np.float32)
        g = src.read(2, out_shape=(h, WIDTH), resampling=Resampling.nearest).astype(np.float32)
        bl = src.read(1, out_shape=(h, WIDTH), resampling=Resampling.nearest).astype(np.float32)
    valid = (r != -9999) & (g != -9999) & (bl != -9999)
    rgb = np.stack([r, g, bl], axis=-1)
    minc = rgb.min(axis=2)
    good = valid & (minc >= 150) & (minc <= 1100)
    _RGB_CACHE[y] = (rgb, good)
    return rgb, good


def truecolor_png(year: int, out: Path, ref_year: int = 2020):
    years = [2000, 2005, 2010, 2015, 2020, 2025]
    data = {y: _read_rgb_year(y) for y in years}
    base, base_good = data[year]
    rgb = base.copy()
    filled = base_good.copy()
    # 云/亮斑/黑条/缺口：按其他年份优先 2020 → 2015 → 2010 ... 补绘（仅展示）
    order = [2020, 2015, 2010, 2005, 2000, 2025]
    for y in order:
        if y == year:
            continue
        ref, ref_good = data[y]
        take = (~filled) & ref_good
        rgb[take] = ref[take]
        filled |= take
    lo, hi = np.percentile(rgb[filled], (2, 98))
    rgb = np.clip((rgb - lo) / max(hi - lo, 1) * 255, 0, 255)
    rgba = np.dstack([rgb.astype(np.uint8), np.where(filled, 255, 0).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(out, optimize=True)


def osm_png(gpkg: Path, out: Path, kind: str, bounds, color: str, linewidth=0.18, size=2.0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    gdf = gpd.read_file(gpkg)
    fig = plt.figure(figsize=(14, 11.56), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ax.set_xlim(bounds[0], bounds[2]); ax.set_ylim(bounds[1], bounds[3])
    if gdf.geometry.geom_type.isin(["LineString", "MultiLineString"]).any():
        gdf.plot(ax=ax, color=color, linewidth=linewidth, alpha=0.85)
    else:
        gdf.plot(ax=ax, color=color, markersize=size, alpha=0.8)
    # GeoPandas 会切换 equal aspect 并缩窄 axes；必须恢复整幅画布和自动纵横比，
    # 否则要素只占图片中间约 86% 宽度，仍按整幅 bounds 叠加时会偏移。
    ax.set_aspect("auto")
    ax.set_position([0, 0, 1, 1])
    ax.set_xlim(bounds[0], bounds[2])
    ax.set_ylim(bounds[1], bounds[3])
    fig.savefig(out, transparent=True, dpi=100, pad_inches=0)
    plt.close(fig)


def main():
    groups = []
    items = []
    def add_group(gid, label, note=""):
        groups.append({"id": gid, "label": label, "note": note, "years": [], "items": []})
    def add_item(it):
        items.append(it)
        for g in groups:
            if g["id"] == it["group"]:
                if it["year"] not in g["years"]:
                    g["years"].append(it["year"])
                g["items"].append(it["id"])
    # CLCD
    gid = "clcd"; add_group(gid, "CLCD 地类图（六类）", "CLCD 2000–2025，30m；9 类→项目六类；参考/验证")
    for y in [2000, 2005, 2010, 2015, 2020, 2025]:
        tif = CLEAN / "CLCD" / f"CLCD_{y}_重庆_30m.tif"
        png = OUT / f"clcd_{y}.png"; class_png(tif, png, CLCD_RECLASS)
        add_item(meta_item(tif, png, gid, y, f"CLCD {y} 地类图",
                           [{"code": k, "name": CLASS_NAMES[k], "color": CLASS_COLORS[k]} for k in sorted(CLASS_COLORS)],
                           "CLCD（武汉大学，30m，9类）→ 项目六类", "参考/验证；不含 6 冰雪、9 湿地像元", "类别编码"))
    # Globe
    gid = "globe"; add_group(gid, "GlobeLand30 参考（六类）", "GlobeLand30 10 类 → 项目六类；30m；仅 2000/2010/2020")
    for y in [2000, 2010, 2020]:
        tif = CLEAN / "地表覆盖" / f"GlobeLand30_{y}_重庆_30m.tif"
        png = OUT / f"globe_{y}.png"; class_png(tif, png, GLC_RECLASS)
        add_item(meta_item(tif, png, gid, y, f"GlobeLand30 {y} 参考",
                           [{"code": k, "name": CLASS_NAMES[k], "color": CLASS_COLORS[k]} for k in sorted(CLASS_COLORS)],
                           "GlobeLand30（自然资源部/NGCC，30m，10类）→ 项目六类", "交叉验证参考", "类别编码"))
    # Landsat truecolor (RGBA + 2020 fill for cloud/gap only for display)
    gid = "landsat"; add_group(gid, "Landsat 真彩色（参考影像）", "30m；云/条带/缺口用其他年份补绘（仅展示）；非分类结果")
    for y in [2000, 2005, 2010, 2015, 2020, 2025]:
        tif = CLEAN / "Landsat" / f"Landsat_{y}_重庆_30m.tif"
        png = OUT / f"landsat_{y}.png"; truecolor_png(y, png, 2020 if y != 2020 else 2015)
        add_item(meta_item(tif, png, gid, y, f"Landsat {y} 真彩色",
                           [{"name": "真彩色", "color": "#3E6E4F"}],
                           "Landsat 5/7/8/9 Collection 2 L2（30m，六波段）", "云/条带/缺口用其他年份补绘（仅展示）；非分类结果", ""))
    # DEM
    gid = "dem"; add_group(gid, "DEM 地形（高程/晕渲）", "ASTER GDEM V3 30m；EPSG:4490")
    tif = CLEAN / "DEM" / "重庆市_DEM_30m.tif"; png = OUT / "dem.png"; dem_png(tif, png)
    add_item(meta_item(tif, png, gid, 2025, "DEM 地形",
                       [{"name": "低", "color": "#2C7BB6"}, {"name": "中", "color": "#C7E9B4"}, {"name": "高", "color": "#FFFFBF"}],
                       "ASTER GDEM V3（30m）", "高程/坡度地形因子；仅用于展示", "m"))
    # population
    gid = "pop"; add_group(gid, "人口密度（100m）", "长江经济带 100m 人口密度；2000–2020；无 2025")
    for y in [2000, 2005, 2010, 2015, 2020]:
        tif = CLEAN / "人口密度" / f"人口密度_{y}_重庆_100m.tif"
        png = OUT / f"pop_{y}.png"; continuous_png(tif, png, log=True)
        add_item(meta_item(tif, png, gid, y, f"人口密度 {y}",
                           [{"name": "低", "color": BLUES[0]}, {"name": "高", "color": BLUES[-1]}],
                           "长江经济带 100m 人口密度（geodata）", "人/格点；对数拉伸显示", "人"))
    # GDP
    gid = "gdp"; add_group(gid, "GDP 密度（1km，实测）", "RESDC 中国GDP空间分布公里网格；2000–2020；当年价")
    for y in [2000, 2005, 2010, 2015, 2020]:
        tif = CLEAN / "GDP" / f"GDP_{y}_重庆_1km.tif"
        png = OUT / f"gdp_{y}.png"; continuous_png(tif, png, log=True)
        add_item(meta_item(tif, png, gid, y, f"GDP 密度 {y}",
                           [{"name": "低", "color": BLUES[0]}, {"name": "高", "color": BLUES[-1]}],
                           "RESDC 中国GDP空间分布公里网格（1km）", "万元/km²；当年价；对数拉伸显示", "万元/km²"))
    # 2025 GDP projection (national, reference only)
    gid = "gdp_proj"; add_group(gid, "GDP 2025 SSP2（全国·仅备查）", "ScienceDB SSP2；1km；2020年价；不是2025实测")
    tif = CLEAN / "GDP" / "GDP_2025_SSP2_China_1km_2020price.tif"; png = OUT / "gdp_2025_ssp2.png"
    continuous_png(tif, png, log=True)
    add_item(meta_item(tif, png, gid, 2025, "GDP 2025 SSP2 投影（全国）",
                       [{"name": "低", "color": BLUES[0]}, {"name": "高", "color": BLUES[-1]}],
                       "ScienceDB SSP v2, SSP2（1km）", "情景投影，非实测；仅备查；与 RESDC 实测不同口径", "万元/km²"))
    # OSM layers：同一快照的四个专题合并为一个组，用 variants 按钮切换
    bounds = [105.2869444, 28.1638889, 110.1905556, 32.2122222]
    add_group(
        "osm",
        "OSM 道路 / POI / 地名 / 水系（2026-12-24）",
        "同一 OpenStreetMap 2026-12-24 快照的四个专题；用按钮切换，不是四个独立年份；现状快照，非历史逐年；© OpenStreetMap contributors，ODbL 1.0",
    )
    groups[-1]["variants"] = [
        {"id": "roads", "label": "道路"}, {"id": "poi", "label": "POI"},
        {"id": "places", "label": "地名"}, {"id": "waterways", "label": "水系"},
    ]
    for gid, variant, label, file, kind, color, lw, size in [
        ("osm_roads", "roads", "OSM 道路（2026-12 快照）", "OSM_重庆_道路.gpkg", "line", "#1F5A99", 0.16, 2),
        ("osm_poi", "poi", "OSM POI（2026-12 快照）", "OSM_重庆_POI.gpkg", "point", "#D73027", 0.16, 2.2),
        ("osm_places", "places", "OSM 地名（2026-12 快照）", "OSM_重庆_地名.gpkg", "point", "#2166AC", 0.16, 2.2),
        ("osm_waterways", "waterways", "OSM 水系（2026-12 快照）", "OSM_重庆_水系.gpkg", "line", "#4A90D9", 0.25, 2),
    ]:
        gpkg = CLEAN / "OSM" / file
        png = OUT / f"{gid}.png"; osm_png(gpkg, png, kind, bounds, color, lw, size)
        add_item({"id": png.stem, "group": "osm", "variant": variant, "year": 2025, "label": label,
                  "url": f"/static/layers/{png.name}?v=20261226", "width": 1400, "height": 1156,
                  "top_left": [bounds[0], bounds[3]], "resolution": [(bounds[2]-bounds[0])/1400, -(bounds[3]-bounds[1])/1156],
                  "extent4490": bounds, "extent3857": extent_3857(*bounds),
                  "source": "OpenStreetMap（Geofabrik 重庆提取，2026-12-24；© OpenStreetMap contributors，ODbL 1.0）", "note": "现状快照，非历史逐年", "unit": "", "legend": [{"name": label.replace("（2026-12 快照）", ""), "color": color}]})
    for g in groups:
        g["record_url"] = RECORD_URLS.get(g["id"], "")
    for it in items:
        it["record_url"] = RECORD_URLS.get(it["group"], "")
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "crs": "EPSG:4490",
        "note": "全部图层来自清洗后的真实数据；PNG 采用 EPSG:4490 网格重采样，extent3857 为 ImageStatic 定位范围。",
        "groups": groups, "items": items,
    }
    (OUT / "catalog.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"WROTE {OUT / 'catalog.json'}: {len(items)} items, {len(groups)} groups")


if __name__ == "__main__":
    main()
