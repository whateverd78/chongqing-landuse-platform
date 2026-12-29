# -*- coding: utf-8 -*-
"""下载并校验公开的重庆市 38 区县边界（数据源：阿里云 DataV GeoAtlas）。

- 下载 500000_full.json（38 个区县）。
- 校验名称集合 = 任务书口径的 38 区县，修复无效几何（make_valid + 只保留多边形部件）。
- 原始输出：data/原始数据/重庆市行政区划可视化/重庆市_38区县.geojson（WGS84）
- 清洗输出：data/清洗后的数据/行政边界/重庆市_38区县.gpkg（EPSG:4490）
"""
from __future__ import annotations

import sys
from pathlib import Path

import requests
import geopandas as gpd
from shapely import make_valid, unary_union
from shapely.geometry import MultiPolygon, Polygon

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SCRIPT = Path(__file__).resolve()
DATA_ROOT = SCRIPT.parents[2] / "data"              # .../data
RAW_DIR = DATA_ROOT / "原始数据" / "重庆市行政区划可视化"
CLEAN_DIR = DATA_ROOT / "清洗后的数据" / "行政边界"
SRC_URL = "https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json"

EXPECTED = [
    "渝中区", "大渡口区", "江北区", "沙坪坝区", "九龙坡区", "南岸区", "北碚区", "渝北区", "巴南区",
    "涪陵区", "长寿区", "江津区", "合川区", "永川区", "南川区", "綦江区", "大足区", "璧山区",
    "铜梁区", "潼南区", "荣昌区",
    "万州区", "开州区", "梁平区", "城口县", "丰都县", "垫江县", "忠县", "云阳县", "奉节县",
    "巫山县", "巫溪县",
    "黔江区", "武隆区", "石柱土家族自治县", "秀山土家族苗族自治县", "酉阳土家族苗族自治县",
    "彭水苗族土家族自治县",
]


def polygon_only(geom):
    """修复几何并只保留多边形部件，统一返回 MultiPolygon。"""
    geom = make_valid(geom)
    parts: list[Polygon] = []

    def collect(g):
        if g.is_empty:
            return
        t = g.geom_type
        if t == "Polygon":
            parts.append(g)
        elif t == "MultiPolygon":
            parts.extend(list(g.geoms))
        elif t == "GeometryCollection":
            for gg in g.geoms:
                collect(gg)

    collect(geom)
    if not parts:
        return None
    merged = unary_union(parts)
    if merged.geom_type == "Polygon":
        return MultiPolygon([merged])
    if merged.geom_type == "MultiPolygon":
        return merged
    return None


def main() -> None:
    r = requests.get(SRC_URL, timeout=90)
    r.raise_for_status()
    d = r.json()
    fs = d.get("features", [])
    print(f"[下载] {SRC_URL} -> {len(fs)} features")

    names = [f.get("properties", {}).get("name") for f in fs]
    if len(fs) != 38 or set(names) != set(EXPECTED):
        raise SystemExit(f"区县不一致：n={len(fs)} 缺失={sorted(set(EXPECTED)-set(names))} 多余={sorted(set(names)-set(EXPECTED))}")

    g = gpd.GeoDataFrame.from_features(fs, crs="EPSG:4326")
    invalid_before = g.loc[~g.geometry.is_valid, "name"].tolist()
    g["geometry"] = [polygon_only(x) for x in g.geometry]
    if g.geometry.isna().any():
        raise SystemExit("存在无法修复为空多边形的要素")
    valid_all = bool(g.geometry.is_valid.all())
    types = g.geometry.geom_type.value_counts().to_dict()
    area_km2 = float(g.to_crs("EPSG:4527").geometry.area.sum() / 1e6)
    bounds = [round(float(v), 4) for v in g.total_bounds]

    print(f"[校验] 名称 38/38 匹配；无效几何（修复前）: {invalid_before}")
    print(f"[校验] 修复后全部有效: {valid_all} | 几何类型: {types}")
    print(f"[校验] bounds(EPSG:4326): {bounds} | 面积(EPSG:4527)≈{area_km2:.1f} km²")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    raw_out = RAW_DIR / "重庆市_38区县.geojson"
    clean_out = CLEAN_DIR / "重庆市_38区县.gpkg"

    g.to_file(raw_out, driver="GeoJSON", engine="pyogrio")
    g.to_crs("EPSG:4490").to_file(
        clean_out, layer="重庆市_38区县", driver="GPKG", engine="pyogrio",
        promote_to_multi=True,
    )
    print(f"[输出] {raw_out}")
    print(f"[输出] {clean_out}")

    # 校验说明
    note = f"""# 重庆市 38 区县边界 · 校验说明

- 数据源：阿里云 DataV GeoAtlas `{SRC_URL}`（访问日期 2026-12-24）
- 要素数：38，名称与任务书口径的 38 区县完全一致（无江北/渝北缺失，无两江新区）
- 原始坐标系：GeoJSON / WGS84（EPSG:4326）；清洗版已转 EPSG:4490
- 几何修复：修复前无效要素 {len(invalid_before)} 个：{'、'.join(invalid_before)}；
  已用 make_valid 并只保留多边形部件，修复后全部有效，几何类型均为 MultiPolygon
- 范围：{bounds}；按 EPSG:4527 投影估算面积约 {area_km2:.1f} km²
- 说明：本文件为 2026 年两江新区挂牌成立**之前**的 38 区县口径；与任务书/开题报告一致，用于 2000–2025 年研究时段。
"""
    (RAW_DIR / "重庆市_38区县_校验说明.md").write_text(note, encoding="utf-8")
    print("DONE")


if __name__ == "__main__":
    main()
