# -*- coding: utf-8 -*-
"""OSM 重庆提取（Geofabrik 2026-12-24 快照）四图层清洗。

输入：原始数据/OSM/chongqing.gpkg（WGS84/CRS84，当前快照）
      gis_osm_roads_free（道路 157,995）/ gis_osm_pois_free（POI 7,764）
      / gis_osm_places_free（地名 3,719）/ gis_osm_waterways_free（水系 4,193）
处理：逐图层读取 → 几何修复 → 重投影到 EPSG:4490 → 按重庆市边界裁剪 →
      过滤裁剪产生的退化几何（按图层几何维度）→ 写 GPKG
输出：../清洗后的数据/OSM/OSM_重庆_道路.gpkg、OSM_重庆_POI.gpkg、
      OSM_重庆_地名.gpkg、OSM_重庆_水系.gpkg（EPSG:4490）

说明：OSM 为 2026-12-24 当前快照，不是 2000–2020 历史路网/POI；历史时段用
      GDB 1:250 万（清洗后的数据/基础地理信息/重庆市基础地理信息_裁剪.gpkg）。
      许可 ODbL 1.0，使用时注明 “© OpenStreetMap contributors”。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely import make_valid

SCRIPT = Path(__file__).resolve()
DATA_ROOT = SCRIPT.parents[2] / "data"
RAW = DATA_ROOT / "原始数据"
OUT = DATA_ROOT / "清洗后的数据"
OSM_GPKG = RAW / "OSM" / "chongqing.gpkg"
OUT_OSM = OUT / "OSM"

BOUNDARY_CANDIDATES = [
    RAW / "重庆市行政区划可视化" / "重庆市行政边界.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市行政区划可视化.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市_市.geojson",
    RAW / "重庆市行政区划可视化.geojson",
]
BOUNDARY_FILE = next((p for p in BOUNDARY_CANDIDATES if p.exists()), BOUNDARY_CANDIDATES[1])

LAYERS = {
    "gis_osm_roads_free": "道路",
    "gis_osm_pois_free": "POI",
    "gis_osm_places_free": "地名",
    "gis_osm_waterways_free": "水系",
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


def _geom_family(gt: str) -> str:
    if gt in ("Point", "MultiPoint"):
        return "point"
    if gt in ("LineString", "MultiLineString", "LinearRing"):
        return "line"
    if gt in ("Polygon", "MultiPolygon"):
        return "polygon"
    return "other"


def main() -> None:
    t0 = time.time()
    log("=" * 70)
    log("OSM 清洗开始 " + time.strftime("%Y-%m-%d %H:%M:%S"))
    OUT_OSM.mkdir(parents=True, exist_ok=True)
    if not OSM_GPKG.exists():
        log(f"[OSM] 缺口：未找到 {OSM_GPKG}")
        return

    bnd = gpd.read_file(BOUNDARY_FILE)
    if bnd.crs is None:
        bnd = bnd.set_crs("EPSG:4490")
    else:
        bnd = bnd.to_crs("EPSG:4490")
    bnd["geometry"] = bnd.geometry.make_valid()
    bnd_gdf = gpd.GeoDataFrame({"name": ["重庆市"]},
                               geometry=[make_valid(bnd.geometry.union_all())],
                               crs="EPSG:4490")

    metas = []
    for layer, cn_name in LAYERS.items():
        try:
            g = gpd.read_file(OSM_GPKG, layer=layer, engine="pyogrio")
        except Exception as e:  # noqa: BLE001
            log(f"[OSM] {layer} 读取失败：{type(e).__name__}: {e}")
            continue
        log(f"[OSM] {layer} 原始 {len(g)} 个要素 | crs={g.crs}")
        if g.crs is None:
            g = g.set_crs("EPSG:4326")
        g = g.to_crs("EPSG:4490")
        g["geometry"] = g.geometry.make_valid()
        g = gpd.clip(g, bnd_gdf)
        g = g.reset_index(drop=True)
        g = g[~g.geometry.is_empty & g.geometry.notna()]
        fam = _geom_family(str(g.geometry.geom_type.iloc[0])) if len(g) else "other"
        if fam != "other" and len(g):
            before = len(g)
            g = g[g.geometry.geom_type.map(_geom_family) == fam].reset_index(drop=True)
            if before - len(g):
                log(f"  [OSM] {layer}: 过滤退化几何 {before - len(g)} 个")
        out_path = OUT_OSM / f"OSM_重庆_{cn_name}.gpkg"
        g.to_file(out_path, layer=layer, driver="GPKG", engine="pyogrio", promote_to_multi=True)
        log(f"[OSM] {layer} → {out_path.name} | 裁剪后 {len(g)} 个要素 | EPSG:4490")
        metas.append({
            "file": f"OSM/{out_path.name}",
            "type": "vector",
            "crs": "EPSG:4490",
            "layer": layer,
            "features": int(len(g)),
            "geom_type": sorted(g.geometry.geom_type.unique().tolist()) if len(g) else [],
            "fields": list(g.columns),
            "source": f"Geofabrik 重庆市级 OSM 提取（chongqing.gpkg，2026-12-24 快照，WGS84，ODbL）",
            "processing": "读取 → 几何修复 → 重投影 EPSG:4490 → 按重庆市边界裁剪 → 过滤退化几何 → GPKG",
        })

    manifest_path = OUT / "manifest.json"
    if manifest_path.exists() and metas:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        existing = {o["file"] for o in manifest.get("outputs", [])}
        for m in metas:
            if m["file"] not in existing:
                manifest.setdefault("outputs", []).append(m)
        manifest["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        log("[manifest] 已合并 OSM 产物元数据")

    log("=" * 70)
    log(f"OSM 清洗完成，用时 {time.time() - t0:.1f}s")
    print("OSM_MANIFEST_UPDATED:", bool(metas))


if __name__ == "__main__":
    main()
