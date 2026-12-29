# -*- coding: utf-8 -*-
"""土地利用转移矩阵：六时相两两相邻区间 + 首末期的六类×六类面积矩阵。

方法：对两期分类栅格做像素级交叉表（numpy），并把栅格重投影到 CGCS2000 高斯-克吕格
EPSG:4527 后按像元面积累加，得到「期初地类 → 期末地类」的转移面积矩阵（公顷）。

文献依据：转移矩阵是土地利用变化研究的经典方法（Pontius et al. 2004 等）。
数据缺失即退出，绝不编造假转移。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import numpy as np
import pandas as pd
import rasterio

from common.io import (
    CLASS_CODES,
    CLASS_NAMES,
    CRS_AREA,
    EPOCHS,
    ensure_dir,
    load_config,
    reproject_raster,
    require,
)


def _transition_counts(arr1: np.ndarray, arr2: np.ndarray, nodata: int = 255):
    """两期分类栅格（同网格）的六类×六类像素计数矩阵。"""
    f1 = arr1.ravel().astype(np.int64)
    f2 = arr2.ravel().astype(np.int64)
    mask = (f1 != nodata) & (f2 != nodata) & np.isin(f1, CLASS_CODES) & np.isin(f2, CLASS_CODES)
    key = f1[mask] * 100 + f2[mask]  # 编码对 (from*100+to)
    counts = np.zeros((len(CLASS_CODES), len(CLASS_CODES)), dtype=np.int64)
    idx_from = {c: i for i, c in enumerate(CLASS_CODES)}
    idx_to = {c: i for i, c in enumerate(CLASS_CODES)}
    uniq, cnt = np.unique(key, return_counts=True)
    for k, n in zip(uniq, cnt):
        fr, to = k // 100, k % 100
        if fr in idx_from and to in idx_to:
            counts[idx_from[fr], idx_to[to]] = n
    return counts


def _area_matrix(arr1, arr2, cell_m2, nodata):
    """计数矩阵 → 面积矩阵（公顷）。"""
    counts = _transition_counts(arr1, arr2, nodata)
    return counts * (cell_m2 / 1e4)


def _load_aligned(raster1: Path, raster2: Path):
    """重投影两期栅格到 EPSG:4527 并读回对齐数组（同 shape 校验）。"""
    p1 = reproject_raster(raster1, CRS_AREA)
    p2 = reproject_raster(raster2, CRS_AREA)
    with rasterio.open(p1) as s1, rasterio.open(p2) as s2:
        a1, a2 = s1.read(1), s2.read(1)
        if a1.shape != a2.shape:
            raise SystemExit(
                f"数据缺口：两期栅格网格不一致（{a1.shape} vs {a2.shape}），需统一重采样，"
                f"获取方式见 docs/01_数据下载指南.md"
            )
        cell_m2 = float(abs(s1.transform.a * s1.transform.e))
        nodata = s1.nodata if s1.nodata is not None else 255
    return a1, a2, cell_m2, nodata


def main() -> None:
    cfg = load_config()
    classified_dir = Path(cfg["paths"]["classified_dir"])
    result_dir = ensure_dir(Path(cfg["paths"]["result_dir"]) / "transfer_matrix")

    # 相邻区间
    pairs = list(zip(EPOCHS[:-1], EPOCHS[1:]))
    # 首末期（总体）
    pairs.append((EPOCHS[0], EPOCHS[-1]))

    for t1, t2 in pairs:
        r1 = require(classified_dir / f"{t1}_landuse.tif", "先运行 02_classification/train_rf.py")
        r2 = require(classified_dir / f"{t2}_landuse.tif", "先运行 02_classification/train_rf.py")
        a1, a2, cell_m2, nodata = _load_aligned(r1, r2)
        mat = _area_matrix(a1, a2, cell_m2, nodata)

        df = pd.DataFrame(
            mat,
            index=[f"{CLASS_NAMES[c]}({c})" for c in CLASS_CODES],
            columns=[f"{CLASS_NAMES[c]}({c})" for c in CLASS_CODES],
        )
        out = result_dir / f"{t1}_{t2}.csv"
        df.to_csv(out, encoding="utf-8-sig")
        print(f"转移矩阵（期初 {t1} → 期末 {t2}，单位：公顷）→ {out}")
        print(df.round(1).to_string())


if __name__ == "__main__":
    main()
