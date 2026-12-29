# -*- coding: utf-8 -*-
"""景观格局指数：优先 pylandstats，失败回退 numpy 实现（NP/PD/LPI/LSI/SHDI/AI/CONTAG）。

在 CGCS2000 高斯-克吕格（EPSG:4527）等积投影下计算（保证面积/距离的米制意义），
输出六期与三类典型区的景观指数 CSV。

指标（Fragstats 语义）：
- NP   斑块数；PD 斑块密度(个/100ha)；LPI 最大斑块指数(%)；
- LSI  景观形状指数 = 0.25·E/√A；SHDI Shannon 多样性 = -ΣPᵢ·lnPᵢ；
- AI   聚集度 = Σgᵢᵢ/Σmax_gᵢᵢ×100；CONTAG 蔓延度（邻接概率熵）。

数据缺失即退出，绝不编造指数。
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


# ---------------------------------------------------------------------------
# numpy 回退实现
# ---------------------------------------------------------------------------
def _patch_stats(arr: np.ndarray, nodata: int):
    """返回每类斑块数、全部斑块面积列表、最大斑块面积（按像元数）。"""
    from scipy.ndimage import label

    n_classes = len(CLASS_CODES)
    patch_counts = np.zeros(n_classes, dtype=np.int64)
    all_patch_areas: list[int] = []
    max_patch = 0
    for ci, code in enumerate(CLASS_CODES):
        binmask = (arr == code)
        lbl, num = label(binmask, structure=np.ones((3, 3), dtype=int))  # 8邻域
        patch_counts[ci] = num
        if num:
            areas = np.bincount(lbl.ravel())[1:]  # 跳过背景 0
            all_patch_areas.extend(int(a) for a in areas)
            max_patch = max(max_patch, int(areas.max()))
    return patch_counts, all_patch_areas, max_patch


def _adjacency_matrix(arr: np.ndarray, nodata: int):
    """六类间的邻接矩阵 G[i,k]（四邻域、单计数）；G[i,i] 为同类相邻边数。"""
    n = len(CLASS_CODES)
    G = np.zeros((n, n), dtype=np.int64)
    # 编码 → 索引 的查找表（编码最大 60）
    lut = np.full(61, -1, dtype=np.int64)
    for i, c in enumerate(CLASS_CODES):
        lut[c] = i

    def add_pairs(a: np.ndarray, b: np.ndarray):
        valid = np.isin(a, CLASS_CODES) & np.isin(b, CLASS_CODES)
        ia = lut[a[valid]]
        ib = lut[b[valid]]
        np.add.at(G, (ia, ib), 1)

    add_pairs(arr[:, :-1], arr[:, 1:])   # 水平
    add_pairs(arr[:-1, :], arr[1:, :])   # 垂直
    return G


def _numpy_metrics(arr: np.ndarray, nodata: int, cell_m2: float) -> dict:
    """numpy 回退：计算七项景观指数。arr 为等积投影下的分类栅格。"""
    n = len(CLASS_CODES)
    total_cells = int(np.isin(arr, CLASS_CODES).sum())
    if total_cells == 0:
        raise SystemExit("数据缺口：分类栅格无有效像元，获取方式见 docs/01_数据下载指南.md")

    cell_area_ha = cell_m2 / 1e4
    total_area_ha = total_cells * cell_area_ha

    patch_counts, all_patch_areas, max_patch = _patch_stats(arr, nodata)
    G = _adjacency_matrix(arr, nodata)

    np_total = int(patch_counts.sum())
    pd = np_total / total_area_ha * 100.0 if total_area_ha else 0.0  # 个/100ha
    lpi = (max_patch / total_cells) * 100.0

    # 总边缘 E：水平/垂直相邻且标签不同（把 nodata 视为背景）
    left, right = arr[:, :-1], arr[:, 1:]
    top, bottom = arr[:-1, :], arr[1:, :]
    E = int((left != right).sum() + (top != bottom).sum())
    lsi = 0.25 * E / np.sqrt(total_cells) if total_cells else 0.0

    areas_cells = np.array([int((arr == c).sum()) for c in CLASS_CODES], dtype=np.float64)
    prop = areas_cells / total_cells
    prop_pos = prop[prop > 0]
    shdi = float(-np.sum(prop_pos * np.log(prop_pos)))

    # AI：同类相邻边数 / 最大可能同类相邻边数（紧凑方形近似）
    g_ii = np.diag(G).astype(np.float64)
    max_g = np.array([2.0 * a - 2.0 * np.sqrt(a) if a > 1 else 0.0 for a in areas_cells])
    ai = float(np.sum(g_ii) / np.sum(max_g) * 100.0) if np.sum(max_g) else 0.0

    # CONTAG：Fragstats 蔓延度
    Gsum = G.sum(axis=1, keepdims=True)
    Gsum[Gsum == 0] = 1  # 防除零
    pk = G / Gsum
    p = prop
    contag = 0.0
    for i in range(n):
        for k in range(n):
            if p[i] > 0 and pk[i, k] > 0:
                contag += p[i] * pk[i, k] * np.log(p[i] * pk[i, k])
    contag = (1.0 + contag / (2.0 * np.log(n))) * 100.0 if n > 1 else 0.0

    return {
        "np": np_total, "pd": round(pd, 4), "lpi": round(lpi, 4),
        "lsi": round(lsi, 4), "shdi": round(shdi, 6),
        "ai": round(ai, 4), "contag": round(contag, 4),
        "total_area_ha": round(total_area_ha, 2),
    }


# ---------------------------------------------------------------------------
# pylandstats 优先入口
# ---------------------------------------------------------------------------
def _compute_metrics(arr: np.ndarray, nodata: int, cell_m2: float) -> dict:
    """优先 pylandstats；失败（未安装/接口异常/版本不兼容）回退 numpy 实现。"""
    cell_m = float(np.sqrt(cell_m2))
    try:
        import pylandstats as pls

        ls = pls.Landscape(arr, res=(cell_m, cell_m), nodata=nodata)
        lm = ls.landscape_metrics_df
        metrics = {
            "np": int(lm["number_of_patches"].iloc[0]),
            "pd": round(float(lm["patch_density"].iloc[0]), 4),
            "lpi": round(float(lm["largest_patch_index"].iloc[0]), 4),
            "lsi": round(float(lm["landscape_shape_index"].iloc[0]), 4),
            "shdi": round(float(lm["shannon_diversity_index"].iloc[0]), 6),
            "ai": round(float(lm["aggregation_index"].iloc[0]), 4),
            "contag": round(float(lm["contagion"].iloc[0]), 4),
        }
        # 面积（ha）
        valid = np.isin(arr, CLASS_CODES)
        metrics["total_area_ha"] = round(float(valid.sum()) * cell_m2 / 1e4, 2)
        return metrics
    except Exception:
        return _numpy_metrics(arr, nodata, cell_m2)


def main() -> None:
    cfg = load_config()
    classified_dir = Path(cfg["paths"]["classified_dir"])
    result_dir = ensure_dir(Path(cfg["paths"]["result_dir"]) / "landscape")

    rows = []
    for epoch in EPOCHS:
        r = require(classified_dir / f"{epoch}_landuse.tif", "先运行 02_classification/train_rf.py")
        proj = reproject_raster(r, CRS_AREA)
        with rasterio.open(proj) as src:
            arr = src.read(1)
            cell_m2 = float(abs(src.transform.a * src.transform.e))
            nodata = src.nodata if src.nodata is not None else 255
        m = _compute_metrics(arr, nodata, cell_m2)
        m["epoch"] = epoch
        rows.append(m)
        print(f"{epoch}: NP={m['np']} PD={m['pd']} LPI={m['lpi']} LSI={m['lsi']} "
              f"SHDI={m['shdi']} AI={m['ai']} CONTAG={m['contag']}")

    df = pd.DataFrame(rows)[["epoch", "np", "pd", "lpi", "lsi", "shdi", "ai", "contag", "total_area_ha"]]
    out = result_dir / "landscape_metrics.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"景观指数：{out}")


if __name__ == "__main__":
    main()
