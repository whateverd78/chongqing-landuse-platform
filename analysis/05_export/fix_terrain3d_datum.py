# -*- coding: utf-8 -*-
"""修正 3D 地形页中 38 区县界线/区县标签的 GCJ-02 → WGS84 基准。

背景：
- 3D 地形网格、地形纹理和市级外轮廓使用项目市级边界（WGS84/CGCS2000）；
- 3D 的 38 区县界线及 38 个区县标签来自 DataV 原始 38 区县（GCJ-02）；
- 两者基准不一致，3D 中区县界线/名称相对地形整体偏移；
- OSM 城市/乡镇标签本身为 WGS84，不能整体转换；市级外轮廓也不能动。

本脚本只修改：
- backend/app/static/terrain3d/boundaries.json 的 districts（38 区县）；
- backend/app/static/terrain3d/labels.json 中 kind=district 的 38 个标签。
city/town 标签、city 轮廓、2D 边界、OSM 图层、地形纹理均不改。
"""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

import geopandas as gpd
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import transform as shapely_transform

MAIN = Path(__file__).resolve().parents[2]
RAW = MAIN.parent / "data" / "原始数据" / "重庆市行政区划可视化" / "重庆市_38区县.geojson"
CITY = MAIN.parent / "data" / "清洗后的数据" / "行政边界" / "重庆市行政边界.geojson"
TERRAIN = MAIN / "backend" / "app" / "static" / "terrain3d"
BACKUP = TERRAIN / "_backup_before_datum_fix"

A = 6378245.0
EE = 0.00669342162296594323


def _out_of_china(lon: float, lat: float) -> bool:
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _tlat(x: float, y: float) -> float:
    r = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    r += (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return r


def _tlon(x: float, y: float) -> float:
    r = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    r += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return r


def wgs2gcj(lon: float, lat: float):
    if _out_of_china(lon, lat):
        return lon, lat
    dlat = _tlat(lon - 105.0, lat - 35.0)
    dlon = _tlon(lon - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1.0 - EE * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = dlat * 180.0 / ((A * (1.0 - EE)) / (magic * sqrtmagic) * math.pi)
    dlon = dlon * 180.0 / (A / sqrtmagic * math.cos(radlat) * math.pi)
    return lon + dlon, lat + dlat


def gcj2wgs(lon: float, lat: float):
    wlon, wlat = lon, lat
    for _ in range(12):
        glon, glat = wgs2gcj(wlon, wlat)
        if abs(glon - lon) < 1e-10 and abs(glat - lat) < 1e-10:
            break
        wlon -= glon - lon
        wlat -= glat - lat
    return wlon, wlat


def geom_rings(geom):
    rings = []
    polys = []
    if isinstance(geom, Polygon):
        polys = [geom]
    elif isinstance(geom, MultiPolygon):
        polys = list(geom.geoms)
    elif geom.geom_type == "GeometryCollection":
        for g in geom.geoms:
            rings.extend(geom_rings(g))
        return rings
    for poly in polys:
        if poly.is_empty:
            continue
        rings.append([[round(x, 6), round(y, 6)] for x, y in poly.exterior.coords])
        for interior in poly.interiors:
            rings.append([[round(x, 6), round(y, 6)] for x, y in interior.coords])
    return rings


def main() -> None:
    BACKUP.mkdir(parents=True, exist_ok=True)
    for name in ("boundaries.json", "labels.json", "meta.json"):
        src = TERRAIN / name
        if src.exists() and not (BACKUP / name).exists():
            shutil.copy2(src, BACKUP / name)

    city = gpd.read_file(CITY).to_crs("EPSG:4326")
    city_geom = city.geometry.union_all()

    raw = gpd.read_file(RAW).to_crs("EPSG:4326")
    raw = raw.copy()
    raw["geometry"] = raw.geometry.apply(
        lambda g: shapely_transform(lambda x, y, z=None: gcj2wgs(x, y), g)
    )

    boundaries = json.loads((TERRAIN / "boundaries.json").read_text(encoding="utf-8"))
    old_by_name = {d["name"]: d for d in boundaries.get("districts", [])}
    new_districts = []
    for _, row in raw.iterrows():
        name = row["name"]
        geom = row.geometry.intersection(city_geom)
        old = old_by_name.get(name, {})
        new_districts.append({
            "name": name,
            "adcode": old.get("adcode", ""),
            "rings": geom_rings(geom),
        })
    boundaries["districts"] = new_districts
    (TERRAIN / "boundaries.json").write_text(
        json.dumps(boundaries, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 每次从备份中的原始标签读取，避免重复执行时二次转换。
    labels_src = BACKUP / "labels.json" if (BACKUP / "labels.json").exists() else TERRAIN / "labels.json"
    labels = json.loads(labels_src.read_text(encoding="utf-8"))
    changed = 0
    for item in labels:
        if item.get("kind") == "district":
            lon, lat = gcj2wgs(float(item["lon"]), float(item["lat"]))
            item["lon"] = round(lon, 6)
            item["lat"] = round(lat, 6)
            changed += 1
    (TERRAIN / "labels.json").write_text(
        json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print("districts", len(new_districts), "district labels shifted", changed)
    print("backup", BACKUP)


if __name__ == "__main__":
    main()
