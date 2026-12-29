# -*- coding: utf-8 -*-
"""T5a：把 PLUS 2030 三情景转为一张图可叠加的 RGBA 变化 PNG、统计与图层清单。

输入：
- 2025 基期分类（T3）
- 2030 三情景（T4）
输出：
- backend/app/static/scenarios/landuse_2030_{code}_change.png（相对 2025 变化像元；
  按 2030 新地类着色，未变化透明；2× 下采样用于 Web 叠加）
- backend/app/static/scenarios/scenarios.json（图层清单、范围、图例、面积统计）
- backend/app/static/scenarios/stats.json（/api/simulation/result 本地回退）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer

from common.io import CLASS_CODES, CLASS_NAMES, SCENARIOS, ensure_dir, load_config

MAIN = Path(__file__).resolve().parents[2]
STATIC = MAIN / "backend/app/static/scenarios"
COLORS = {
    10: (243, 196, 63, 230),
    20: (34, 139, 84, 230),
    30: (146, 197, 82, 230),
    40: (42, 116, 198, 230),
    50: (214, 39, 40, 230),
    60: (166, 155, 143, 230),
}
SCENARIO_NAMES = {code: name for _, (code, name) in SCENARIOS.items()}


def main():
    cfg = load_config()
    cls_dir = Path(cfg["paths"]["classified_dir"])
    sim_dir = Path(cfg["paths"]["result_dir"]) / "simulation"
    out_dir = ensure_dir(STATIC)
    base_path = cls_dir / "2025_landuse.tif"
    with rasterio.open(base_path) as src:
        base = src.read(1)
        transform = src.transform
        crs = src.crs
        bounds = src.bounds
        h, w = src.shape
    valid = np.isin(base, CLASS_CODES)
    # 面积：EPSG:4490 为 1 弧秒网格；按行用球面近似（1°≈111.32 km，经向乘 cos(纬度)），
    # 不用固定 30m×30m，否则重庆纬度带会高估约 8%。
    lat = transform.f + (np.arange(h) + 0.5) * transform.e
    row_area_km2 = (np.abs(transform.a) * 111.32 * np.cos(np.deg2rad(lat))
                    * np.abs(transform.e) * 111.32)
    items, stats = [], {}
    for _, (code, label) in SCENARIOS.items():
        p = sim_dir / f"landuse_2030_{code}.tif"
        if not p.exists():
            raise SystemExit(f"数据缺口：缺少 2025/2030 情景 {p}")
        with rasterio.open(p) as src:
            scen = src.read(1)
        svalid = valid & np.isin(scen, CLASS_CODES)
        scen_rows = []
        for c in CLASS_CODES:
            m = (scen == c) & svalid
            counts = m.sum(axis=1)
            area = float((counts.astype(np.float64) * row_area_km2).sum())
            scen_rows.append({"class": c, "name": CLASS_NAMES[c], "area_km2": round(area, 4)})
        stats[code] = scen_rows
        # 2× 下采样变化叠加层：未变化透明，变化像元按 2030 新类着色
        changed = svalid & (scen != base)
        sh, sw = changed.shape
        h2, w2 = sh // 2, sw // 2
        # 取变化像元在 2×2 块中的汇总；用最近邻抽样保留类别
        ch_small = changed[: h2 * 2 : 2, : w2 * 2 : 2]
        scen_small = scen[: h2 * 2 : 2, : w2 * 2 : 2]
        rgba = np.zeros((h2, w2, 4), dtype=np.uint8)
        for c, color in COLORS.items():
            m = ch_small & (scen_small == c)
            rgba[m] = color
        png = out_dir / f"landuse_2030_{code}_change.png"
        Image.fromarray(rgba, mode="RGBA").save(png, optimize=True)
        # extent
        extent4490 = [float(bounds.left), float(bounds.bottom), float(bounds.right), float(bounds.top)]
        transformer = Transformer.from_crs(crs, "EPSG:3857", always_xy=True)
        xs = [extent4490[0], extent4490[2], extent4490[0], extent4490[2]]
        ys = [extent4490[1], extent4490[1], extent4490[3], extent4490[3]]
        ex, ey = transformer.transform(xs, ys)
        items.append({
            "code": code,
            "name": label,
            "url": f"/static/scenarios/{png.name}",
            "extent4490": extent4490,
            "extent3857": [min(ex), min(ey), max(ex), max(ey)],
            "width": w2, "height": h2,
            "year": 2030,
            "variant": "change",
            "is_change": True,
            "note": (
                f"2030 {label}情景相对 2025 的变化像元（2× 下采样显示，未变化透明）；"
                "分类/PLUS 为低精度非正式参考结果，不作正式规划依据。"
            ),
            "legend": [
                {"code": c, "name": CLASS_NAMES[c], "color": "#%02x%02x%02x" % COLORS[c][:3]}
                for c in CLASS_CODES
            ],
            "stats": {
                "type": "landcover",
                "classes": scen_rows,
                "source": "PLUS 2030 非正式模拟（真实 2020/2025 分类 + 七因子）",
                "note": "基于 T2b 人工样本（类别失衡）与非正式分类；草地/未利用地样本极少，面积谨慎解读。",
            },
        })
        print(code, label, "changed_pixels", int(changed.sum()), "png", png.stat().st_size)
    (out_dir / "scenarios.json").write_text(
        json.dumps({"generated_at": "2026-12-29", "status": "非正式/演示/参考", "items": items, "stats": stats}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print("写出", out_dir / "scenarios.json")


if __name__ == "__main__":
    main()
