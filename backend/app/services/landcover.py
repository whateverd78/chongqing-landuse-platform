# -*- coding: utf-8 -*-
"""后端「参考地类统计」服务（无 PostGIS 也能给出真实统计）。

优先级：
1. 读取 analysis/05_export/export_overviews.py 生成的缓存
   ``backend/app/static/stats/landcover_stats.json``；
2. 缓存缺失且 rasterio 可用时即时计算并写回缓存；
3. 都不可用返回 None，由接口层转成 503 明确提示（绝不编造）。
"""
import os
import sys
from pathlib import Path
from typing import Optional

from flask import current_app

from analysis.common import landcover as lc

_EPOCH_LIST = [2000, 2005, 2010, 2015, 2020, 2025]


def _project_root() -> Path:
    """backend/ 的上级即「主程序」根目录。"""
    return Path(__file__).resolve().parents[3]


def data_root() -> Optional[Path]:
    """清洗后的数据目录：优先 analysis/config.yaml，其次环境变量 DATA_DIR。"""
    try:
        from analysis.common.io import load_config

        cfg = load_config()
        p = cfg.get("paths", {}).get("cleaned_root")
        if p:
            return Path(p)
    except SystemExit:
        pass
    env = os.getenv("DATA_DIR")
    if env:
        p = Path(env)
        return p if p.is_absolute() else (_project_root() / p).resolve()
    return None


def _stats_cache_path() -> Path:
    static = Path(current_app.static_folder or _project_root() / "backend" / "app" / "static")
    return static / "stats" / "landcover_stats.json"


def _compute_stats() -> Optional[dict]:
    """用 rasterio 即时计算参考地类统计（GlobeLand30 + CLCD 清洗产物）。"""
    try:
        import rasterio  # noqa: F401  仅探测可用性
    except ImportError:
        return None

    root = data_root()
    if root is None or not root.exists():
        return None

    globe_dir = root / "地表覆盖"
    clcd_dir = root / "CLCD"
    epochs = []
    for year in _EPOCH_LIST:
        clcd_files = sorted(clcd_dir.glob(f"*{year}*.tif")) if clcd_dir.exists() else []
        if clcd_files:
            tif = clcd_files[0]
            epochs.append(lc.compute_raster_stats(
                tif, lc.RECLASS_CLCD_TO_SIX, year, f"CLCD_{year}（清洗产物）",
            ))
            continue
        g = globe_dir / f"GlobeLand30_{year}_重庆_30m.tif"
        if g.exists():
            epochs.append(lc.compute_raster_stats(
                g, lc.RECLASS_GLC_TO_SIX, year, f"GlobeLand30_{year}（参考地类）",
            ))
    if not epochs:
        return None
    payload = lc.build_stats_payload(epochs)
    try:
        lc.write_stats_json(_stats_cache_path(), payload)
    except OSError:  # noqa: BLE001 —— 缓存写失败不影响返回
        pass
    return payload


def load_stats(compute_if_missing: bool = True) -> Optional[dict]:
    """读缓存；缓存缺失时按需即时计算。"""
    cached = lc.load_stats_json(_stats_cache_path())
    if cached is not None:
        return cached
    return _compute_stats() if compute_if_missing else None


def epoch_stats_or_none(epoch) -> Optional[list]:
    """供 /api/landuse/stat 回退：某时相六类统计（全市口径），无数据返回 None。"""
    if epoch is None:
        return None
    stats = load_stats()
    if not stats:
        return None
    for ep in stats.get("epochs", []):
        if int(ep.get("year")) == int(epoch):
            return [
                {
                    "class": c["class"],
                    "name": c["name"],
                    "area_km2": c["area_km2"],
                    "ratio": c["ratio"],
                    "patch_count": None,
                    "source": ep.get("source"),
                }
                for c in ep.get("classes", [])
            ]
    return None
