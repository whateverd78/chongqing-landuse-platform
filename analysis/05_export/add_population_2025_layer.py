# -*- coding: utf-8 -*-
"""把清洗后的 WorldPop 2025 重庆人口密度接入已有“人口密度”图层组。"""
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

CLEAN = _MAIN.parent / "data" / "清洗后的数据" / "人口密度" / "人口密度_2025_重庆_100m.tif"
CATALOG = _MAIN / "backend" / "app" / "static" / "layers" / "catalog.json"
OUT = _MAIN / "backend" / "app" / "static" / "layers"
BOUNDS = [105.287216, 28.164127, 110.19043, 32.212044]
BLUES = [(247, 251, 255), (222, 235, 247), (158, 202, 225), (66, 146, 198), (8, 81, 156), (8, 48, 107)]


def extent3857():
    b = transform_bounds("EPSG:4490", "EPSG:3857", *BOUNDS)
    return [b[0], b[1], b[2], b[3]]


def main():
    with rasterio.open(CLEAN) as src:
        h = max(1, round(1400 * src.height / src.width))
        arr = src.read(1, out_shape=(h, 1400), resampling=rasterio.enums.Resampling.bilinear)
        a = src.read(1, masked=True).compressed().astype(np.float32)
    v = arr.astype(np.float32)
    valid = np.isfinite(v) & (v > -9000)
    vals = v[valid]
    lo, hi = np.percentile(vals, [2, 98])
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
    Image.fromarray(rgba, "RGBA").save(OUT / "pop_2025.png", optimize=True)

    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    group = next(g for g in cat["groups"] if g["id"] == "pop")
    group["years"] = [2000, 2005, 2010, 2015, 2020, 2025]
    group["note"] = "2000–2020 长江经济带 100m（geodata）；2025 WorldPop R2025A（估算，非普查）；2025 为新增来源"
    group["items"] = [f"pop_{y}" for y in group["years"]]
    cat["items"] = [it for it in cat["items"] if it["id"] != "pop_2025"]
    item = {
        "id": "pop_2025", "group": "pop", "year": 2025, "label": "人口密度 2025（WorldPop R2025A）",
        "url": "/static/layers/pop_2025.png", "width": 1400, "height": int(round(1400 * 4860 / 5880)),
        "top_left": [BOUNDS[0], BOUNDS[3]], "resolution": [(BOUNDS[2] - BOUNDS[0]) / 1400, -(BOUNDS[3] - BOUNDS[1]) / int(round(1400 * 4860 / 5880))],
        "extent4490": BOUNDS, "extent3857": extent3857(),
        "source": "WorldPop 2025 China 100m R2025A（University of Southampton；CC BY 4.0；DOI:10.5258/SOTON/WP00839；估算/alpha，非普查）",
        "note": "2025 估算人口；与 2000–2020 geodata 数据来源不同，跨年对比需谨慎；对数拉伸显示",
        "unit": "人/格点", "record_url": "https://hub.worldpop.org/geodata/summary?id=72927",
        "legend": [{"name": "低", "color": "#F7FBFF"}, {"name": "高", "color": "#08306B"}],
        "stats": {"type": "summary", "rows": [
            {"label": "最小值", "value": round(float(a.min()), 3), "unit": "人/格点"},
            {"label": "最大值", "value": round(float(a.max()), 3), "unit": "人/格点"},
            {"label": "平均值", "value": round(float(a.mean()), 3), "unit": "人/格点"},
            {"label": "有效格点", "value": int(a.size), "unit": "个"},
        ], "note": "WorldPop R2025A 估算；非人口普查；与 2000–2020 geodata 数据口径不同"},
    }
    cat["items"].append(item)
    CATALOG.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
    print("pop 2025 added", len(cat["items"]))


if __name__ == "__main__":
    main()
