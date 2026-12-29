# -*- coding: utf-8 -*-
"""T8后新需求：38 个区县专题信息（土地面积、六类面积、POI、人口、GDP）。

数据：
- 区县边界：data/清洗后的数据/行政边界/重庆市_38区县.gpkg；
- 六类面积：CLCD 2000–2025（参考地类，真实像元；CLCD 参考，不是 T3 正式分类）；
- POI：OSM 2026-12-24；
- 人口：WorldPop 2025 100m（格网人口数求和，估算，不是普查）；
- GDP：RESDC 2020 1km 实测；2025 SSP2 投影（明确标注，不作为实测）。
输出：code/backend/app/static/districts/profiles.json + districts.geojson（展示用）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.features import rasterize
from pyproj import Transformer

from common.io import CLASS_CODES, CLASS_NAMES, ensure_dir, load_config, require
from common.landcover import RECLASS_CLCD_TO_SIX

MAIN = Path(__file__).resolve().parents[2]
OUT_DIR = MAIN / "backend/app/static/districts"
YEARS = [2000, 2005, 2010, 2015, 2020, 2025]
CLASS_POS = {c: i for i, c in enumerate(CLASS_CODES)}  # 10->0 ... 60->5


def row_areas_km2(src, h):
    """逐行球面近似像元面积（km²），与 common.landcover 口径一致。"""
    from common.landcover import _row_areas_m2
    return _row_areas_m2(src.transform.f + src.transform.e * 0.5, src.transform.e, h, src.transform.a) / 1e6


def district_index(gdf, shape, transform):
    shapes = [(geom, i + 1) for i, geom in enumerate(gdf.geometry)]
    return rasterize(shapes, out_shape=shape, transform=transform, fill=0, dtype="int16", all_touched=False)


def zonal_class_areas(cls_arr, dist_idx, row_area):
    """返回 (39,6) km² 的按区县/六类面积矩阵；索引 0 为无效。"""
    out = np.zeros((39, 6), dtype=np.float64)
    h, w = cls_arr.shape
    for r in range(h):
        ids = dist_idx[r]
        cs = cls_arr[r]
        m = (ids > 0) & (cs > 0)
        if not m.any():
            continue
        keys = ids[m].astype(np.int64) * 6 + (cs[m].astype(np.int64) - 1)
        # cs 已映射为 1..6 的序号；-1 后列索引为 0..5
        cnt = np.bincount(keys, minlength=39 * 6).reshape(39, 6)
        out += cnt * row_area[r]
    return out


def area_by_density(weight_arr, dist_idx, row_area, valid_mask, divisor=10000.0):
    """密度（万元/km²）× 行面积（km²）→ 万元 → 亿元（/10000）；返回 (39,)。"""
    out = np.zeros(39, dtype=np.float64)
    h, w = weight_arr.shape
    for r in range(h):
        ids = dist_idx[r]
        vals = weight_arr[r]
        m = (ids > 0) & valid_mask[r] & np.isfinite(vals)
        if m.any():
            out += np.bincount(ids[m], weights=vals[m] * row_area[r], minlength=39)
    return out / divisor


def main():
    cfg = load_config()
    clean = Path(cfg["paths"]["cleaned_root"])
    boundary = require(clean / "行政边界/重庆市_38区县.gpkg", "区县边界")
    gdf = gpd.read_file(boundary).to_crs("EPSG:4490")
    gdf = gdf.sort_values("adcode").reset_index(drop=True)
    if len(gdf) != 38:
        raise SystemExit(f"区县数不是 38：{len(gdf)}")
    # 行政区面积（面积统计用 4527 投影；仅展示行政区几何面积，与分类有效面积分开）
    admin_area = gdf.to_crs("EPSG:4527").area / 1e6

    # ---------- CLCD 六期区县/六类面积 ----------
    class_areas = {str(y): np.zeros((39, 6), dtype=np.float64) for y in YEARS}
    valid_area = {str(y): np.zeros(39, dtype=np.float64) for y in YEARS}
    for y in YEARS:
        p = require(clean / f"CLCD/CLCD_{y}_重庆_30m.tif", f"CLCD {y}")
        with rasterio.open(p) as src:
            raw = src.read(1)
            transform = src.transform
            shape = src.shape
            row_area = row_areas_km2(src, shape[0])
            dist_idx = district_index(gdf, shape, transform)
            # 原生 CLCD -> 六类序号 0..5（0=无效）
            cls = np.zeros(raw.shape, dtype=np.uint8)
            for k, c in RECLASS_CLCD_TO_SIX.items():
                cls[raw == k] = CLASS_POS[c] + 1
            class_areas[str(y)] = zonal_class_areas(cls, dist_idx, row_area)
            valid_area[str(y)] = np.array([
                class_areas[str(y)][i].sum() for i in range(39)
            ])
        print("CLCD", y, "done", flush=True)

    # ---------- 人口：WorldPop 2025 100m（格网人口数，求和） ----------
    pop_path = require(clean / "人口密度/人口密度_2025_重庆_100m.tif", "WorldPop 2025")
    with rasterio.open(pop_path) as src:
        pop = src.read(1).astype(np.float32)
        pop_valid = np.isfinite(pop) & (pop != src.nodata)
        pop[~pop_valid] = 0.0
        dist_pop = district_index(gdf, pop.shape, src.transform)
        pop_sum = np.bincount(dist_pop.ravel(), weights=pop.ravel(), minlength=40)
    # 保留索引 0（区外），区县 d 对应 pop_sum[d]；不要再 [1:] 双重切片
    print("population total (persons):", float(pop_sum[1:].sum()), flush=True)

    # ---------- GDP 2020 实测 1km（万元/km²） ----------
    gdp20_path = require(clean / "GDP/GDP_2020_重庆_1km.tif", "GDP 2020")
    with rasterio.open(gdp20_path) as src:
        g20 = src.read(1).astype(np.float32)
        v20 = np.isfinite(g20) & (g20 != src.nodata)
        g20[~v20] = 0.0
        d20 = district_index(gdf, g20.shape, src.transform)
        area20 = row_areas_km2(src, g20.shape[0])
        gdp2020 = area_by_density(g20, d20, area20, v20, divisor=10000.0)
    print("GDP2020 sum 亿元:", float(gdp2020.sum()), flush=True)

    # ---------- GDP 2025 SSP2 1km（万元/km²，2020价；投影，不是实测） ----------
    gdp25_path = require(clean / "GDP/GDP_2025_SSP2_China_1km_2020price.tif", "GDP 2025 SSP2")
    with rasterio.open(gdp25_path) as src:
        g25 = src.read(1).astype(np.float32)
        v25 = np.isfinite(g25) & (g25 != src.nodata)
        g25[~v25] = 0.0
        # 该文件是 WGS84，边界需重投影到栅格 CRS 后再栅格化
        d25 = district_index(gdf.to_crs(src.crs), g25.shape, src.transform)
        area25 = row_areas_km2(src, g25.shape[0])
        gdp2025 = area_by_density(g25, d25, area25, v25, divisor=10000.0)
    print("GDP2025 SSP2 sum 亿元:", float(gdp2025.sum()), flush=True)

    # ---------- POI ----------
    poi = gpd.read_file(clean / "OSM/OSM_重庆_POI.gpkg").to_crs("EPSG:4490")
    joined = gpd.sjoin(poi, gdf[["adcode", "name", "geometry"]], how="inner", predicate="within")
    poi_total = joined.groupby("adcode").size().to_dict()
    poi_cat = {}
    for code, part in joined.groupby("adcode"):
        c = part["fclass"].value_counts().head(12)
        poi_cat[int(code)] = [{"fclass": str(k), "count": int(v)} for k, v in c.items()]

    # ---------- 输出 ----------
    ensure_dir(OUT_DIR)
    transformer = Transformer.from_crs("EPSG:4490", "EPSG:3857", always_xy=True)
    items = []
    for i, row in gdf.iterrows():
        code = int(row["adcode"])
        b = row.geometry.bounds
        ex, ey = transformer.transform([b[0], b[2], b[0], b[2]], [b[1], b[1], b[3], b[3]])
        ctr = row.geometry.centroid
        cls_years = {}
        for y in YEARS:
            arr = class_areas[str(y)][i + 1]
            total = float(arr.sum())
            cls_years[str(y)] = [
                {"class": c, "name": CLASS_NAMES[c], "area_km2": round(float(arr[j]), 4),
                 "ratio": round(float(arr[j] / total), 4) if total > 0 else 0.0}
                for j, c in enumerate(CLASS_CODES)
            ]
        items.append({
            "code": code, "name": row["name"],
            "area_km2": round(float(admin_area[i]), 4),
            "valid_area_km2": {str(y): round(float(valid_area[str(y)][i + 1]), 4) for y in YEARS},
            "center": [round(float(ctr.x), 6), round(float(ctr.y), 6)],
            "extent4490": [float(b[0]), float(b[1]), float(b[2]), float(b[3])],
            "extent3857": [float(min(ex)), float(min(ey)), float(max(ex)), float(max(ey))],
            "class_areas": cls_years,
            "population": {
                "year": 2025, "value": round(float(pop_sum[i + 1]), 0), "unit": "人",
                "source": "WorldPop 2025 100m 格网人口数求和（估算，非普查）",
            },
            "gdp": {
                "2020": {"value": round(float(gdp2020[i + 1]), 2), "unit": "亿元（2020年价）",
                         "source": "RESDC 2020 1km 实测，密度×面积"},
                "2025_ssp2": {"value": round(float(gdp2025[i + 1]), 2), "unit": "亿元（2020年价）",
                              "source": "ScienceDB SSP2 2025 投影，非实测；仅参考"},
            },
            "poi": {
                "total": int(poi_total.get(code, 0)),
                "top_categories": poi_cat.get(code, []),
                "source": "OSM 2026-12-24 快照；点落在区县边界内计数",
            },
        })
    out = {
        "generated_at": "2026-12-30",
        "status": "区县专题数据集（CLCD参考、非T3正式分类）",
        "years": YEARS,
        "sources": {
            "boundary": "DataV 38区县（已转 WGS84/GCJ 修正；EPSG:4490）",
            "class": "CLCD 2000–2025（参考地类，真实像元；非正式/参考口径）",
            "population": "WorldPop 2025 100m（格网人口数求和，估算）",
            "gdp_2020": "RESDC 2020 1km 实测密度×面积；亿元",
            "gdp_2025": "ScienceDB SSP2 2025 投影；非实测",
            "poi": "OSM 2026-12-24（POI 总数与类别）",
        },
        "note": "六类面积为 CLCD 参考口径，不是 T3 低精度非正式分类；POI 为 2026 快照；人口为 WorldPop 估算；GDP 2025 为 SSP2 投影，不是实测。",
        "items": items,
    }
    (OUT_DIR / "profiles.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    # 供新地图高亮/点击用（WGS84 GeoJSON）
    gdf[["adcode", "name", "geometry"]].to_crs("EPSG:4326").to_file(
        OUT_DIR / "districts.geojson", driver="GeoJSON"
    )
    print("wrote", OUT_DIR / "profiles.json", "items", len(items))


if __name__ == "__main__":
    main()
