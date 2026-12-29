# -*- coding: utf-8 -*-
"""把已清洗的 CNLUCC、夜间灯光接入 2D 数据图层目录。"""
from __future__ import annotations
import json
import sys
from pathlib import Path

_MAIN = Path(__file__).resolve().parents[2]
for _p in (_MAIN, _MAIN.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
import rasterio
from PIL import Image
from rasterio.warp import transform_bounds

from analysis.common import landcover as lc

CLEAN = _MAIN.parent / "data" / "清洗后的数据"
CATALOG = _MAIN / "backend" / "app" / "static" / "layers" / "catalog.json"
OUT = _MAIN / "backend" / "app" / "static" / "layers"
BOUNDS = [105.2869444, 28.1638889, 110.1905556, 32.2122222]
CLASS_COLORS = {10: (253, 233, 169), 20: (26, 152, 80), 30: (166, 217, 106), 40: (33, 102, 172), 50: (215, 48, 39), 60: (189, 189, 189)}
BLUES = [(247, 251, 255), (222, 235, 247), (158, 202, 225), (66, 146, 198), (8, 81, 156), (8, 48, 107)]


def extent3857(bounds):
    west, south = transform_bounds("EPSG:4490", "EPSG:3857", bounds[0], bounds[1], bounds[2], bounds[3])[:2]
    east, north = transform_bounds("EPSG:4490", "EPSG:3857", bounds[0], bounds[1], bounds[2], bounds[3])[2:]
    return [west, south, east, north]


def read_preview(path, width=1200):
    with rasterio.open(path) as src:
        h = max(1, round(width * src.height / src.width))
        arr = src.read(1, out_shape=(h, width), resampling=rasterio.enums.Resampling.nearest)
        return arr


def class_png(tif, out):
    arr = read_preview(tif)
    h, w = arr.shape
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    for code, c in CLASS_COLORS.items():
        rgba[(arr == code), :3] = c
        rgba[(arr == code), 3] = 255
    Image.fromarray(rgba, "RGBA").save(out, optimize=True)


def blue_png(tif, out):
    with rasterio.open(tif) as src:
        h = max(1, round(1200 * src.height / src.width))
        arr = src.read(1, out_shape=(h, 1200), resampling=rasterio.enums.Resampling.bilinear)
        nodata = src.nodata
    v = arr.astype(np.float32)
    valid = np.isfinite(v) & (v > -9000) & (v != nodata)
    if nodata is not None:
        valid &= arr != nodata
    vals = v[valid]
    lo, hi = (np.percentile(vals, [2, 98]) if vals.size else (0, 1))
    t = np.clip((v - lo) / max(hi - lo, 1e-9), 0, 1)
    t = np.log1p(t * 20) / np.log1p(20)
    rgb = np.zeros((*t.shape, 3), dtype=np.float32)
    anchors = np.linspace(0, 1, len(BLUES))
    for i in range(len(BLUES) - 1):
        m = (t >= anchors[i]) & (t <= anchors[i + 1])
        if m.any():
            k = ((t[m] - anchors[i]) / (anchors[i + 1] - anchors[i]))[:, None]
            rgb[m] = np.array(BLUES[i]) * (1 - k) + np.array(BLUES[i + 1]) * k
    rgba = np.dstack([np.clip(rgb, 0, 255).astype(np.uint8), np.where(valid, 255, 0).astype(np.uint8)])
    Image.fromarray(rgba, "RGBA").save(out, optimize=True)


def main():
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    cat["groups"] = [g for g in cat["groups"] if g["id"] not in {"cnlucc", "nightlight"}]
    cat["items"] = [it for it in cat["items"] if it["group"] not in {"cnlucc", "nightlight"}]

    # CNLUCC
    gid = "cnlucc"
    group = {
        "id": gid, "label": "CNLUCC 参考（1km，六类）",
        "note": "CNLUCC 1km；2000–2020 一期一图；2025 官方 1km 仅 VIP、免费缺口，CLCD 2025 作为替代参考；成果标注 RESDC/徐新良",
        "years": [2000, 2005, 2010, 2015, 2020], "items": [],
        "record_url": "https://www.resdc.cn/DOI/DOI.aspx?DOIID=201",
    }
    pos = next((i + 1 for i, g in enumerate(cat["groups"]) if g["id"] == "globe"), len(cat["groups"]))
    cat["groups"].insert(pos, group)
    for y in [2000, 2005, 2010, 2015, 2020]:
        tif = CLEAN / "CNLUCC" / f"CNLUCC_{y}_重庆_1km.tif"
        png = OUT / f"cnlucc_{y}.png"
        class_png(tif, png)
        st = lc.compute_raster_stats(tif, {10: 10, 20: 20, 30: 30, 40: 40, 50: 50, 60: 60}, y, f"CNLUCC_{y}（1km 清洗产物）")
        item = {
            "id": f"cnlucc_{y}", "group": gid, "year": y, "label": f"CNLUCC {y} 参考",
            "url": f"/static/layers/{png.name}", "width": 1200, "height": int(round(1200 * 486 / 588)),
            "top_left": [BOUNDS[0], BOUNDS[3]], "resolution": [(BOUNDS[2] - BOUNDS[0]) / 1200, -(BOUNDS[3] - BOUNDS[1]) / int(round(1200 * 486 / 588))],
            "extent4490": BOUNDS, "extent3857": extent3857(BOUNDS),
            "source": "CNLUCC（中国科学院资源环境科学数据中心，徐新良，1km，六类）",
            "note": "参考/交叉验证；2025 缺口不编造；CNLUCC 与 CLCD 分类体系不同，不能混用",
            "unit": "", "legend": [{"code": k, "name": lc.CLASS_NAMES_ZH[k], "color": "#%02X%02X%02X" % v} for k, v in sorted(CLASS_COLORS.items())],
            "stats": {"type": "landcover", "classes": st["classes"], "total_area_km2": st.get("total_area_km2"), "source": st.get("source"), "note": "CNLUCC 1km 六类；球面面积近似"},
        }
        cat["items"].append(item)
        group["items"].append(item["id"])

    # 夜间灯光
    gid = "nightlight"
    group = {
        "id": gid, "label": "夜间灯光（DMSP/NPP）",
        "note": "DMSP-OLS 2000/2005/2010 + NPP-VIIRS 2015/2020；2025 缺口；两传感器不可直接比较；数据 © NOAA/EOG",
        "years": [2000, 2005, 2010, 2015, 2020], "items": [],
        "record_url": "https://eogdata.mines.edu/products/vnl/",
    }
    pos = next((i + 1 for i, g in enumerate(cat["groups"]) if g["id"] == "gdp_proj"), len(cat["groups"]))
    cat["groups"].insert(pos, group)
    for y in [2000, 2005, 2010, 2015, 2020]:
        tif = CLEAN / "夜间灯光" / f"夜间灯光_{y}_重庆_1km.tif"
        png = OUT / f"nightlight_{y}.png"
        blue_png(tif, png)
        with rasterio.open(tif) as src:
            a = src.read(1, masked=True).compressed().astype(np.float32)
        stats = {
            "type": "summary",
            "rows": [
                {"label": "最小值", "value": round(float(a.min()), 3), "unit": "nW/cm²/sr" if y >= 2015 else "DMSP DN"},
                {"label": "最大值", "value": round(float(a.max()), 3), "unit": "nW/cm²/sr" if y >= 2015 else "DMSP DN"},
                {"label": "平均值", "value": round(float(a.mean()), 3), "unit": "nW/cm²/sr" if y >= 2015 else "DMSP DN"},
                {"label": "有效格点", "value": int(a.size), "unit": "个"},
            ],
            "note": "DMSP-OLS 0–63（uint8，2000–2010）与 NPP-VIIRS（float，2015–2020）口径不同，不可直接比较；对数拉伸显示",
        }
        item = {
            "id": f"nightlight_{y}", "group": gid, "year": y, "label": f"夜间灯光 {y}（{'NPP-VIIRS' if y >= 2015 else 'DMSP-OLS'}）",
            "url": f"/static/layers/{png.name}", "width": 1200, "height": int(round(1200 * 486 / 588)),
            "top_left": [BOUNDS[0], BOUNDS[3]], "resolution": [(BOUNDS[2] - BOUNDS[0]) / 1200, -(BOUNDS[3] - BOUNDS[1]) / int(round(1200 * 486 / 588))],
            "extent4490": BOUNDS, "extent3857": extent3857(BOUNDS),
            "source": "NOAA / Earth Observation Group（Colorado School of Mines）；DMSP-OLS 2000/2005/2010，NPP-VIIRS 2015/2020",
            "note": "现状/历史夜间灯光；2025 缺口；© EOG；DMSP 与 NPP 不可直接比较",
            "unit": "nW/cm²/sr" if y >= 2015 else "DN", "legend": [{"name": "低", "color": "#F7FBFF"}, {"name": "高", "color": "#08306B"}],
            "stats": stats,
        }
        cat["items"].append(item)
        group["items"].append(item["id"])

    CATALOG.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
    print("UPDATED", CATALOG, "groups", len(cat["groups"]), "items", len(cat["items"]))


if __name__ == "__main__":
    main()
