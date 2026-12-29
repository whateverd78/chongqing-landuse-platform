# -*- coding: utf-8 -*-
"""分析管线共享 IO 层：配置读取、数据缺口守卫、栅格/矢量读写、CGCS2000 投影与面积工具。

设计原则（全管线统一，不得偏离）：
1. 所有路径一律通过 :func:`load_config` 从 ``config.yaml`` 解析为绝对路径，脚本不硬编码路径；
2. 所有输入在读取前必须经 :func:`require` 守卫，缺失即 ``raise SystemExit``，
   绝不自动生成或编造假栅格/假统计；
3. 面积/距离统计先投影到 CGCS2000 高斯-克吕格（EPSG:4527）再计算，栅格存储用 EPSG:4490。
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Iterable, Optional

import numpy as np
import yaml

# ---------------------------------------------------------------------------
# 路径定位
# ---------------------------------------------------------------------------
# 本文件位于 <主程序>/analysis/common/io.py：
#   parents[0] = common, parents[1] = analysis, parents[2] = 主程序根目录
ANALYSIS_DIR = Path(__file__).resolve().parents[1]
MAIN_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ANALYSIS_DIR / "config.yaml"

# 数据缺口提示统一指向的下载指南（与任务书约定一致）
DATA_GUIDE = "docs/01_数据下载指南.md"

# 让各脚本能直接 ``from common.io import ...``（把 analysis 目录加入 sys.path）
if str(ANALYSIS_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYSIS_DIR))

# 从共享常量模块透出常量，脚本只需 ``from common.io import CRS_GEO``
from .constants import (  # noqa: E402,F401
    CRS_GEO,
    CRS_AREA,
    LANDUSE_CLASSES,
    CLASS_CODES,
    CLASS_NAMES,
    CLASS_COLORS,
    EPOCHS,
    FACTORS,
    SCENARIOS,
    TARGET_YEAR,
    ACCURACY_TARGETS,
    SAMPLE_PER_CLASS_MIN,
    TRAIN_VAL_SPLIT,
    PLUS_VALIDATION_KAPPA,
)


# ---------------------------------------------------------------------------
# 配置读取
# ---------------------------------------------------------------------------
def load_config(config_path: Optional[str | Path] = None) -> dict:
    """读取 ``config.yaml``，并把 ``paths.*`` 相对路径解析为绝对 ``Path``。

    ``config.yaml`` 中的相对路径以「主程序根目录」（analysis 的上级）为基准。
    返回的 ``cfg["paths"]`` 全部为绝对路径；另附 ``cfg["_main_root"]`` 与
    ``cfg["_config_path"]`` 供脚本溯源。
    """
    p = Path(config_path) if config_path else CONFIG_PATH
    if not p.exists():
        raise SystemExit(f"数据缺口：需要配置文件 {p}，获取方式见 {DATA_GUIDE}")
    with open(p, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    paths = cfg.get("paths") or {}
    resolved: dict[str, Optional[Path]] = {}
    for key, value in paths.items():
        if value is None or value == "":
            resolved[key] = None
            continue
        pv = Path(str(value))
        resolved[key] = pv if pv.is_absolute() else (MAIN_ROOT / pv).resolve()

    cfg["paths"] = resolved
    cfg["_main_root"] = MAIN_ROOT
    cfg["_config_path"] = p.resolve()
    return cfg


def get_path(cfg: dict, key: str, default: Optional[str | Path] = None) -> Optional[Path]:
    """从配置取 ``paths`` 下的绝对路径；缺失时返回 ``default``（不校验存在性）。"""
    val = cfg.get("paths", {}).get(key)
    if val is None and default is not None:
        pv = Path(str(default))
        return pv if pv.is_absolute() else (MAIN_ROOT / pv).resolve()
    return val


# ---------------------------------------------------------------------------
# 数据缺口守卫（全脚本复用，缺失即退出）
# ---------------------------------------------------------------------------
def require(path: str | Path, hint: str = "") -> Path:
    """守卫输入文件/目录：不存在则打印清晰中文提示并 ``SystemExit``。

    提示格式（任务书约定）：
    ``数据缺口：需要 <路径>（<hint>），获取方式见 docs/01_数据下载指南.md``
    """
    p = Path(path)
    if not p.exists():
        msg = f"数据缺口：需要 {p}"
        if hint:
            msg += f"（{hint}）"
        msg += f"，获取方式见 {DATA_GUIDE}"
        raise SystemExit(msg)
    return p


def require_dir(path: str | Path, hint: str = "") -> Path:
    """守卫目录：存在且为目录；否则退出。"""
    p = require(path, hint)
    if not p.is_dir():
        raise SystemExit(f"数据缺口：路径不是目录 {p}，获取方式见 {DATA_GUIDE}")
    return p


def ensure_dir(path: str | Path) -> Path:
    """确保目录存在（输出目录用，允许创建）。"""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------
# 栅格 IO
# ---------------------------------------------------------------------------
def read_raster(path: str | Path) -> tuple[np.ndarray, dict]:
    """读取单波段栅格，返回 ``(array, meta)``，meta 含 transform/crs/nodata/dtype。"""
    import rasterio

    with rasterio.open(path) as src:
        arr = src.read(1)
        meta = src.meta.copy()
    return arr, meta


def write_raster(
    path: str | Path,
    arr: np.ndarray,
    transform,
    crs,
    nodata: Optional[float] = None,
    dtype: Optional[str] = None,
    compress: str = "lzw",
) -> Path:
    """写出单波段 GeoTIFF，自动创建父目录。"""
    import rasterio

    path = Path(path)
    ensure_dir(path.parent)
    profile = {
        "driver": "GTiff",
        "height": arr.shape[0],
        "width": arr.shape[1],
        "count": 1,
        "dtype": dtype or arr.dtype,
        "crs": crs,
        "transform": transform,
        "compress": compress,
    }
    if nodata is not None:
        profile["nodata"] = nodata
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr, 1)
    return path


def reproject_raster(
    src_path: str | Path,
    dst_crs,
    dst_path: Optional[str | Path] = None,
    resampling: str = "nearest",
) -> Path:
    """重投影栅格到目标 CRS，返回输出路径。

    参数 ``dst_crs`` 接受 ``EPSG:xxxx`` 字符串或 pyproj CRS 对象；
    ``resampling`` 取 rasterio Resampling 名称（nearest/bilinear/cubic）。
    """
    import rasterio
    from rasterio.warp import Resampling, calculate_default_transform, reproject

    src_path = Path(src_path)
    if dst_path is None:
        dst_path = src_path.with_name(src_path.stem + "_proj.tif")
    res = getattr(Resampling, resampling) if isinstance(resampling, str) else resampling

    with rasterio.open(src_path) as src:
        transform, width, height = calculate_default_transform(
            src.crs, dst_crs, src.width, src.height, *src.bounds
        )
        kwargs = src.meta.copy()
        kwargs.update({"crs": dst_crs, "transform": transform, "width": width, "height": height})
        with rasterio.open(dst_path, "w", **kwargs) as dst:
            for i in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, i),
                    destination=rasterio.band(dst, i),
                    src_transform=src.transform,
                    src_crs=src.crs,
                    dst_transform=transform,
                    dst_crs=dst_crs,
                    resampling=res,
                )
    return Path(dst_path)


def rasterize_geometries(
    geometries: Iterable[Any],
    out_shape: tuple[int, int],
    transform,
    fill: float = 0,
    default_value: float = 1,
    all_touched: bool = False,
) -> np.ndarray:
    """把矢量几何栅格化到给定网格（线/面均可），返回 ndarray。"""
    from rasterio.features import rasterize

    return rasterize(
        shapes=geometries,
        out_shape=out_shape,
        transform=transform,
        fill=fill,
        default_value=default_value,
        all_touched=all_touched,
    )


# ---------------------------------------------------------------------------
# 矢量 IO
# ---------------------------------------------------------------------------
def read_vector(path: str | Path, layer: Optional[str] = None):
    """读取矢量文件为 GeoDataFrame。"""
    import geopandas as gpd

    return gpd.read_file(path, layer=layer)


# ---------------------------------------------------------------------------
# CGCS2000 投影与面积/距离统计工具
# ---------------------------------------------------------------------------
def parse_crs(crs):
    """归一化 CRS：接受 ``EPSG:xxxx`` / EPSG 数字 / pyproj CRS，返回 CRS 对象。"""
    from pyproj import CRS

    return crs if isinstance(crs, CRS) else CRS.from_user_input(crs)


def cell_area_m2(raster_path: str | Path, area_crs: str = CRS_AREA) -> float:
    """把栅格重投影到高斯-克吕格等面积投影后，返回单个像元面积（m²）。

    面积统计必须先投影到 CGCS2000 高斯-克吕格（EPSG:4527）再算，避免地理坐标
    下随纬度变化的像元面积误差。
    """
    import rasterio

    proj = reproject_raster(raster_path, area_crs)
    with rasterio.open(proj) as src:
        return float(abs(src.transform.a * src.transform.e))


def class_areas_ha(
    raster_path: str | Path,
    class_codes: Optional[list[int]] = None,
    area_crs: str = CRS_AREA,
) -> dict[int, float]:
    """统计各地类面积（公顷）。

    将分类栅格重投影到 EPSG:4527 后按像元计数累加，返回 ``{地类编码: 公顷}``。
    """
    import rasterio

    proj = reproject_raster(raster_path, area_crs)
    with rasterio.open(proj) as src:
        arr = src.read(1)
        cell_m2 = float(abs(src.transform.a * src.transform.e))
    codes = list(class_codes) if class_codes else CLASS_CODES
    return {int(c): float(np.count_nonzero(arr == c) * cell_m2 / 1e4) for c in codes}


def sample_points_xy(gdf, raster_transform) -> list[tuple[int, int]]:
    """把点 GeoDataFrame 的坐标转换为栅格行列号（需已在栅格 CRS 下）。"""
    rows, cols = [], []
    for pt in gdf.geometry:
        col, row = ~raster_transform * (pt.x, pt.y)
        rows.append(int(row))
        cols.append(int(col))
    return list(zip(rows, cols))


if __name__ == "__main__":  # pragma: no cover
    # 自检：打印解析出的关键路径与常量，不读写任何数据
    _cfg = load_config()
    print("主程序根目录:", MAIN_ROOT)
    print("配置路径:", _cfg["_config_path"])
    for _k, _v in _cfg["paths"].items():
        print(f"  paths.{_k} = {_v}")
    print("六类:", LANDUSE_CLASSES)
    print("时相:", EPOCHS)
