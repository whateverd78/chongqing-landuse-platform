# -*- coding: utf-8 -*-
"""把重庆 3D 地形（六期 CLCD 覆盖，1×/25× 页内切换）接入 /api/layers。"""
from __future__ import annotations
import json
import sys
from pathlib import Path

_MAIN = Path(__file__).resolve().parents[2]
CATALOG = _MAIN / "backend" / "app" / "static" / "layers" / "catalog.json"
META = _MAIN / "backend" / "app" / "static" / "terrain3d" / "meta.json"
RECORD = "/static/docs/terrain3d.html"
YEARS = [2000, 2005, 2010, 2015, 2020, 2025]
CLASSES = [
    {"name": "耕地", "color": "#FDE9A9"},
    {"name": "林地", "color": "#1A9850"},
    {"name": "草地", "color": "#A6D96A"},
    {"name": "水域", "color": "#2166AC"},
    {"name": "建设用地", "color": "#D73027"},
    {"name": "未利用地", "color": "#BDBDBD"},
]


def main():
    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    meta = json.loads(META.read_text(encoding="utf-8"))
    # 删除旧版 1×/25× 分组、来源网页分组
    cat["groups"] = [g for g in cat["groups"] if g["id"] not in {"terrain3d", "terrain3d_1x", "terrain3d_25x", "terrain_web"}]
    cat["items"] = [it for it in cat["items"] if it["group"] not in {"terrain3d", "terrain3d_1x", "terrain3d_25x", "terrain_web"}]
    [w, s, e, n] = meta["bounds"]
    group = {
        "id": "terrain3d",
        "label": "重庆地形图（3D 模型）",
        "note": "30m DEM + CLCD 六期 / GlobeLand30 三期地表覆盖 + OSM 地名 + 重庆市 38 区县边界；1×/25× 在 3D 内切换",
        "years": YEARS,
        "items": [f"terrain3d_{y}" for y in YEARS],
        "record_url": RECORD,
    }
    # 默认首页第一个数据图层
    cat["groups"].insert(0, group)
    for year in YEARS:
        item = {
            "id": f"terrain3d_{year}",
            "group": "terrain3d",
            "year": year,
            "label": "重庆地形图（3D 模型）",
            "url": "",
            "model_url": "/static/models/terrain_1x.glb",
            "viewer": "3d",
            "exaggerations": [1, 25],
            "width": 0,
            "height": 0,
            "extent4490": [w, s, e, n],
            "extent3857": [],
            "source": "DEM：ASTER GDEM V3 30m（清洗 DEM）；覆盖：CLCD 2000–2025 / GlobeLand30 2000/2010/2020；边界：重庆市及 38 区县（DataV.GeoAtlas，仅供学习交流）；地名：© OpenStreetMap contributors，OSM 2026-12-24 快照（ODbL 1.0）",
            "note": "按重庆市行政边界裁剪修复；768 列高分辨率网格；1×/25× 在 3D 内切换；地表覆盖、行政边界、OSM 标注可分别开关",
            "unit": "",
            "record_url": RECORD,
            "legend": CLASSES,
            "stats": {
                "type": "summary",
                "rows": [
                    {"label": "当前年份", "value": year, "unit": ""},
                    {"label": "起伏倍率", "value": "1× / 25×（3D 内切换）", "unit": ""},
                    {"label": "地形网格", "value": f"{meta['cols']}×{meta['rows']}", "unit": ""},
                    {"label": "标高范围", "value": f"{meta['heightMin']:.1f}–{meta['heightMax']:.1f}", "unit": "m"},
                    {"label": "覆盖范围", "value": f"{w:.2f}–{e:.2f}°E, {s:.2f}–{n:.2f}°N", "unit": ""},
                    {"label": "地表覆盖", "value": "CLCD 六期 / Globe 三期", "unit": ""},
                    {"label": "行政边界", "value": "重庆市 + 38 区县", "unit": ""},
                    {"label": "地名标注", "value": "区县 + OSM 城市/镇", "unit": ""},
                    {"label": "运行方式", "value": "离线", "unit": ""},
                ],
                "note": "基于真实清洗数据的离线重建版；数据来源与处理见记录页",
            },
        }
        cat["items"].append(item)
    CATALOG.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
    print("UPDATED", CATALOG, "groups", len(cat["groups"]), "items", len(cat["items"]))


if __name__ == "__main__":
    main()
