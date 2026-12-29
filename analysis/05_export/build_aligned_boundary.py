# -*- coding: utf-8 -*-
"""生成“一张图”显示用行政边界：统一外轮廓 + 38 区县内部界线。

背景：
- 数据图层（Landsat/CLCD/DEM/GDP 等）统一按项目市级边界裁剪；
- DataV 的 38 区县边界是 GCJ-02，且其外轮廓与项目市级边界/数据掩膜存在差异；
- 直接把未经纠正的 38 区县整面叠加，会出现“地图与边界肉眼错位”。

本脚本不修改原始边界、不伪造几何：
1. 读取项目市级边界（与数据掩膜一致）作为统一外轮廓；
2. 读取 DataV 38 区县 raw（GCJ-02），做 GCJ-02→WGS84 坐标还原；
3. 取 38 区县内部界线，裁剪到市级边界内，去掉与市级外轮廓重合的部分；
4. 输出 FeatureCollection：kind=outer 的市级外轮廓 + kind=internal 的区县内部界线。
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from shapely.geometry import mapping
from shapely.ops import transform, unary_union

import geopandas as gpd

MAIN_ROOT = Path(__file__).resolve().parents[2]
CLEAN = MAIN_ROOT.parent / "data" / "清洗后的数据" / "行政边界"
RAW = MAIN_ROOT.parent / "data" / "原始数据" / "重庆市行政区划可视化"
OUT = MAIN_ROOT / "backend" / "app" / "static" / "geodata" / "重庆市_38区县_显示边界.geojson"
OUT_FRONTEND = MAIN_ROOT / "frontend" / "public" / "data" / "重庆市_38区县_显示边界.geojson"

A = 6378245.0
EE = 0.00669342162296594323


def _out_of_china(lon: float, lat: float) -> bool:
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _transform_lat(x: float, y: float) -> float:
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x: float, y: float) -> float:
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def _wgs2gcj(lon: float, lat: float) -> tuple[float, float]:
    if _out_of_china(lon, lat):
        return lon, lat
    dlat = _transform_lat(lon - 105.0, lat - 35.0)
    dlon = _transform_lon(lon - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = math.sin(radlat)
    magic = 1.0 - EE * magic * magic
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((A * (1.0 - EE)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (A / sqrtmagic * math.cos(radlat) * math.pi)
    return lon + dlon, lat + dlat


def _gcj2wgs(lon: float, lat: float) -> tuple[float, float]:
    """迭代反算 GCJ-02 → WGS84（与 DataV/高德 GCJ-02 对应）。"""
    wlon, wlat = lon, lat
    for _ in range(12):
        glon, glat = _wgs2gcj(wlon, wlat)
        wlon -= glon - lon
        wlat -= glat - lat
        if abs(glon - lon) < 1e-10 and abs(glat - lat) < 1e-10:
            break
    return wlon, wlat


def main() -> None:
    city = gpd.read_file(CLEAN / "重庆市行政边界.geojson").to_crs("EPSG:4326")
    city_poly = city.geometry.union_all()

    # DataV 原始 38 区县为 GCJ-02，必须还原成 WGS84 后再与 WGS84 市级边界/数据叠合。
    d38 = gpd.read_file(RAW / "重庆市_38区县.geojson").to_crs("EPSG:4326")
    d38["geometry"] = d38.geometry.apply(
        lambda g: transform(lambda x, y, z=None: _gcj2wgs(x, y), g)
    )

    # 区县边界线（含外边缘）→ 与市级面相交 → 去掉与市级外轮廓重合的部分
    d38_lines = unary_union([g.boundary for g in d38.geometry if g is not None and not g.is_empty])
    city_line = city_poly.boundary
    internal = d38_lines.intersection(city_poly).difference(city_line.buffer(0.00035))
    if internal.is_empty:
        raise SystemExit("数据缺口：无法从 38 区县边界得到内部界线")

    features = [
        {
            "type": "Feature",
            "properties": {
                "kind": "outer",
                "name": "重庆市",
                "source": "项目市级边界（与数据掩膜一致；EPSG:4490 转 4326）",
            },
            "geometry": mapping(city_poly),
        },
        {
            "type": "Feature",
            "properties": {
                "kind": "internal",
                "name": "38 区县内部界线",
                "source": "DataV.GeoAtlas 38 区县（GCJ-02→WGS84 坐标还原）；裁剪至项目市级边界",
            },
            "geometry": mapping(internal),
        },
    ]
    payload = {"type": "FeatureCollection", "features": features}
    for out in (OUT, OUT_FRONTEND):
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        print("WROTE", out, "bytes", out.stat().st_size)
    print("city bounds", city_poly.bounds)
    print("38 raw bounds", d38.total_bounds)
    print("internal type", internal.geom_type)


if __name__ == "__main__":
    main()
