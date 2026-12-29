# -*- coding: utf-8 -*-
"""数据状态盘点（供 /api/health 扩展）：只做文件存在性检查，不做重计算。

所有结论均来自真实文件系统；缺什么如实列出，绝不编造。
"""
import json
from pathlib import Path

from flask import current_app

from analysis.common.constants import EPOCHS


def _static_dir() -> Path:
    return Path(current_app.static_folder)


def build_data_status() -> dict:
    """盘点清洗数据、概览 PNG 与统计缓存的状态。"""
    from app.services import landcover

    root = landcover.data_root()
    status: dict = {
        "data_root": str(root) if root else None,
        "data_root_exists": bool(root and root.exists()),
    }
    if root is None or not root.exists():
        status["note"] = "未找到清洗后的数据目录（analysis/config.yaml 或环境变量 DATA_DIR）"
        return status

    status["landsat"] = {
        str(y): (root / "Landsat" / f"Landsat_{y}_重庆_30m.tif").exists() for y in EPOCHS
    }
    status["dem"] = (root / "DEM" / "重庆市_DEM_30m.tif").exists()
    status["boundary_district_gpkg"] = (root / "行政边界" / "重庆市_38区县.gpkg").exists()
    status["boundary_city_geojson"] = (root / "行政边界" / "重庆市行政边界.geojson").exists()
    status["globe30"] = {
        str(y): (root / "地表覆盖" / f"GlobeLand30_{y}_重庆_30m.tif").exists()
        for y in (2000, 2010, 2020)
    }
    clcd_dir = root / "CLCD"
    status["clcd_cleaned"] = (
        {str(y): bool(list(clcd_dir.glob(f"*{y}*.tif"))) for y in EPOCHS}
        if clcd_dir.exists() else {str(y): False for y in EPOCHS}
    )
    status["gdp"] = (root / "GDP" / "GDP_2025_SSP2_China_1km_2020price.tif").exists()

    # 概览 PNG 与统计缓存
    ov_json = _static_dir() / "overviews" / "overviews.json"
    if ov_json.exists():
        try:
            items = json.loads(ov_json.read_text(encoding="utf-8")).get("items", [])
            png_missing = []
            for it in items:
                rel = it["url"].lstrip("/")
                if rel.startswith("static/"):
                    rel = rel[len("static/"):]
                if not (_static_dir() / rel).exists():
                    png_missing.append(it["year"])
            status["overviews"] = {
                "generated": True,
                "count": len(items),
                "png_missing": png_missing,
            }
        except (json.JSONDecodeError, OSError, KeyError):
            status["overviews"] = {"generated": False, "detail": "overviews.json 解析失败"}
    else:
        status["overviews"] = {
            "generated": False,
            "detail": "请运行 python analysis/05_export/export_overviews.py 生成",
        }

    status["stats_cache"] = (_static_dir() / "stats" / "landcover_stats.json").exists()
    status["boundary_geojson"] = (_static_dir() / "geodata" / "重庆市_38区县.geojson").exists()
    return status
