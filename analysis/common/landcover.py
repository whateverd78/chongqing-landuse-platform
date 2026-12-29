# -*- coding: utf-8 -*-
"""参考地类统计共享逻辑：GlobeLand30 / CLCD → 项目六类像元统计（真实数据，绝不编造）。

口径（与 docs/03_数据字典.md 一致）：
- GlobeLand30 原生 10 类 → 项目六类重分类表 :data:`RECLASS_GLC_TO_SIX`；
- CLCD 原生 9 类 → 项目六类重分类表 :data:`RECLASS_CLCD_TO_SIX`；
- 面积用球面近似（R=6371008.8m，逐行纬度积分），与统一网格 1 弧秒（EPSG:4490）一致；
  正式口径（EPSG:4527 高斯-克吕格投影面积）由 03_change_analysis 管线在六期分类栅格
  产出后计算，这里仅作为「参考地类」的概览统计，输出中如实标注 source 与口径说明。

本模块由后端（/api/stats）与 analysis/05_export/export_overviews.py 共用；
重依赖（numpy/rasterio）全部惰性导入，保证后端在缺库时也能正常导入本模块。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

# 项目六类（编码: 中文名）——与分析常量 constants.CLASS_NAMES 一致
CLASS_NAMES_ZH: dict[int, str] = {
    10: "耕地", 20: "林地", 30: "草地",
    40: "水域", 50: "建设用地", 60: "未利用地",
}

# GlobeLand30 原生编码 → 项目六类（参考口径；分类管线产出的六类栅格为准）
RECLASS_GLC_TO_SIX: dict[int, int] = {
    10: 10,   # 耕地 → 耕地
    20: 20,   # 林地 → 林地
    30: 30,   # 草地 → 草地
    40: 30,   # 灌木地 → 草地
    50: 40,   # 湿地 → 水域
    60: 40,   # 水体 → 水域
    70: 30,   # 苔原 → 草地（重庆无此像元）
    80: 50,   # 人造地表 → 建设用地
    90: 60,   # 裸地 → 未利用地
    100: 60,  # 冰川和永久积雪 → 未利用地
}

# CLCD 原生编码 → 项目六类（CLCD 清洗产物就位后使用）
RECLASS_CLCD_TO_SIX: dict[int, int] = {
    1: 10,   # 耕地
    2: 20,   # 森林
    3: 20,   # 灌木 → 林地
    4: 30,   # 草地
    5: 40,   # 水体
    6: 60,   # 冰雪 → 未利用地
    7: 60,   # 裸地 → 未利用地
    8: 50,   # 不透水面 → 建设用地
    9: 40,   # 湿地 → 水域
}

# 球面近似半径（m，WGS84 平均半径，常见 GIS 口径）
EARTH_RADIUS_M = 6371008.8


def _row_areas_m2(top_lat: float, dy_deg: float, rows: int, dx_deg: float):
    """逐行像元球面面积（m²）。

    top_lat 为第 0 行中心纬度，dy_deg 为行方向纬度步长（北朝上栅格为负）。
    面积 = R² * Δλ(rad) * |sin(lat_top) - sin(lat_bottom)|，取绝对值兼容南北朝向。
    """
    import numpy as np

    dx = np.deg2rad(abs(dx_deg))
    lats_top = np.deg2rad(top_lat + np.arange(rows) * dy_deg)
    lats_bottom = np.deg2rad(top_lat + (np.arange(rows) + 1) * dy_deg)
    return EARTH_RADIUS_M ** 2 * dx * np.abs(np.sin(lats_top) - np.sin(lats_bottom))


def compute_raster_stats(
    tif_path: Path,
    reclass: dict[int, int],
    year: int,
    source_label: str,
) -> dict:
    """读取单波段分类栅格，按六类聚合像元数与面积（真实像元计数）。

    面积口径：
    - 地理坐标（EPSG:4490 等）：球面近似，逐行纬度积分；
    - 投影坐标（米制）：像元面积 = |a * e|；
    - CRS 未知：跳过面积（area 置 None），只给像元计数。
    """
    import numpy as np
    import rasterio

    with rasterio.open(tif_path) as src:
        arr = src.read(1)
        height, width = arr.shape
        transform = src.transform
        crs = src.crs
        nodata = src.nodata

    # 分类栅格 0 一律视为 NoData（GlobeLand30/CLCD 均如此）
    valid = arr > 0
    if nodata is not None:
        valid = valid & (arr != nodata)

    # 逐行像元面积（m²），按 CRS 类型选择口径
    if crs is not None and crs.is_geographic:
        row_areas = _row_areas_m2(transform.f, transform.e, height, transform.a)
        area_method = "spherical_row_integration"
    elif crs is not None and crs.is_projected:
        cell_m2 = abs(transform.a * transform.e)
        row_areas = np.full(height, cell_m2, dtype=np.float64)
        area_method = "projected_cell_area"
    else:
        row_areas = None
        area_method = "unavailable"

    present_codes, code_counts = np.unique(arr[valid], return_counts=True)
    present = {int(c): int(n) for c, n in zip(present_codes, code_counts)}

    classes = []
    total_area = 0.0
    for six_code in sorted(CLASS_NAMES_ZH):
        src_codes = [k for k, v in reclass.items() if v == six_code]
        pixels = sum(present.get(k, 0) for k in src_codes)
        area_km2 = None
        if row_areas is not None:
            area_km2 = 0.0
            for k in src_codes:
                if present.get(k, 0) == 0:
                    continue
                row_counts = (arr == k).sum(axis=1).astype(np.float64)
                area_km2 += float((row_counts * row_areas).sum())
            area_km2 = area_km2 / 1e6
            total_area += area_km2
        classes.append({
            "class": six_code,
            "name": CLASS_NAMES_ZH[six_code],
            "pixel_count": pixels,
            "area_km2": round(area_km2, 2) if area_km2 is not None else None,
        })
    for c in classes:
        c["ratio"] = round(c["area_km2"] / total_area, 6) if (c["area_km2"] is not None and total_area) else None

    return {
        "year": year,
        "source": source_label,
        "source_file": str(tif_path),
        "area_method": area_method,
        "total_pixels": int(valid.sum()),
        "total_area_km2": round(total_area, 2) if total_area else None,
        "classes": classes,
    }


def build_stats_payload(epoch_stats: list[dict]) -> dict:
    """组装 /api/stats 与缓存 JSON 的完整响应体。"""
    return {
        "note": (
            "参考地类统计：由真实分类栅格按像元聚合；GlobeLand30 仅覆盖 2000/2010/2020，"
            "其余年份待 CLCD 清洗产物就位后自动纳入。面积按球面近似（1 弧秒网格逐行积分），"
            "正式面积口径以 03_change_analysis 管线（EPSG:4527 投影）产出为准。"
        ),
        "area_method": "spherical_row_integration",
        "reclass_globe": RECLASS_GLC_TO_SIX,
        "reclass_clcd": RECLASS_CLCD_TO_SIX,
        "class_names": CLASS_NAMES_ZH,
        "epochs": epoch_stats,
    }


def write_stats_json(path: Path, payload: dict) -> Path:
    """写统计缓存 JSON（UTF-8，ensure_ascii=False）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return path


def load_stats_json(path: Path) -> Optional[dict]:
    """读统计缓存 JSON；不存在/损坏返回 None。"""
    if not path.exists():
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return None
