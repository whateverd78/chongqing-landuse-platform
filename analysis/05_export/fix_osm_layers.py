# -*- coding: utf-8 -*-
"""修复 OSM 四个专题图层的绘图范围，并把它们合并成一个“OSM”图层组。

问题：osm_png 中 GeoPandas 的 plot 会把 axes 设为等比例并缩小 axes 位置
（约 0.8646 宽），但图层元数据仍声明整幅 bounds；图片被 ImageStatic 按整幅
经纬度范围叠加后，OSM 要素相对其它图层/边界发生水平压缩和偏移。
修复：绘图后强制 aspect='auto' 并恢复 axes 为 [0,0,1,1]，再按整幅 bounds 重绘。
同时把 osm_roads/osm_poi/osm_places/osm_waterways 合并为一个组 `osm`，
用 variants 供前端以按钮切换（同一 2026-12-24 快照的不同专题）。
"""
from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MAIN = Path(__file__).resolve().parents[2]
CLEAN = MAIN.parent / "data" / "清洗后的数据" / "OSM"
OUT = MAIN / "backend" / "app" / "static" / "layers"
CATALOG = OUT / "catalog.json"
BOUNDS = [105.2869444, 28.1638889, 110.1905556, 32.2122222]

SPECS = [
    ("osm_roads", "OSM_重庆_道路.gpkg", "#1F5A99", 0.16, 2),
    ("osm_poi", "OSM_重庆_POI.gpkg", "#D73027", 0.16, 2.2),
    ("osm_places", "OSM_重庆_地名.gpkg", "#2166AC", 0.16, 2.2),
    ("osm_waterways", "OSM_重庆_水系.gpkg", "#4A90D9", 0.25, 2),
]


def main():
    for gid, file, color, lw, size in SPECS:
        # 输出名沿用原 id（osm_roads/osm_poi/osm_places/osm_waterways）
        gdf = gpd.read_file(CLEAN / file)
        fig = plt.figure(figsize=(14, 11.56), dpi=100)
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_axis_off()
        ax.set_xlim(BOUNDS[0], BOUNDS[2])
        ax.set_ylim(BOUNDS[1], BOUNDS[3])
        if gdf.geometry.geom_type.isin(["LineString", "MultiLineString"]).any():
            gdf.plot(ax=ax, color=color, linewidth=lw, alpha=0.85)
        else:
            gdf.plot(ax=ax, color=color, markersize=size, alpha=0.8)
        ax.set_aspect("auto")
        ax.set_position([0, 0, 1, 1])
        ax.set_xlim(BOUNDS[0], BOUNDS[2])
        ax.set_ylim(BOUNDS[1], BOUNDS[3])
        png = OUT / f"{gid}.png"
        fig.savefig(png, transparent=True, dpi=100)
        plt.close(fig)
        print("redraw", png)

    cat = json.loads(CATALOG.read_text(encoding="utf-8"))
    old_ids = {"osm", "osm_roads", "osm_poi", "osm_places", "osm_waterways"}
    pos = next((i for i, g in enumerate(cat["groups"]) if g["id"] in old_ids), len(cat["groups"]))
    cat["groups"] = [g for g in cat["groups"] if g["id"] not in old_ids]
    variant_labels = [("roads", "道路"), ("poi", "POI"), ("places", "地名"), ("waterways", "水系")]
    group = {
        "id": "osm",
        "label": "OSM 道路 / POI / 地名 / 水系（2026-12-24）",
        "note": "同一 OpenStreetMap 2026-12-24 快照的四个专题；用下方按钮切换，不是四个独立年份；现状快照，非历史逐年；© OpenStreetMap contributors，ODbL 1.0",
        "years": [2025],
        "variants": [{"id": k, "label": v} for k, v in variant_labels],
        "items": ["osm_roads", "osm_poi", "osm_places", "osm_waterways"],
        "record_url": "https://download.geofabrik.de/asia/china/chongqing/",
    }
    cat["groups"].insert(pos, group)
    by_id = {it["id"]: it for it in cat["items"]}
    for (code, _label), gid in zip(variant_labels, ["osm_roads", "osm_poi", "osm_places", "osm_waterways"]):
        it = by_id[gid]
        it["group"] = "osm"
        it["variant"] = code
        it["year"] = 2025
        it["record_url"] = group["record_url"]
        it["url"] = it["url"].split("?")[0] + "?v=20261226"
    cat["items"] = [it for it in cat["items"] if it["id"] != "osm_extra"]
    CATALOG.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
    print("merged groups", len(cat["groups"]), "items", len(cat["items"]))


if __name__ == "__main__":
    main()
