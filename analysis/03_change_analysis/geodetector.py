# -*- coding: utf-8 -*-
"""地理探测器（Geodetector）：因子探测 + 交互探测。

方法（王劲峰、徐成东，2017，《地理探测器：原理与展望》）：
- 因子探测  q = 1 − Σ_h (N_h·σ_h²) / (N·σ²)
  其中 h 为因子分层，N_h/σ_h² 为第 h 层样本量与方差；q∈[0,1] 越大解释力越强。
- 连续因子先按 config ``geodetector.discretize``（quantile）离散化为 ``bins`` 层。
- 交互探测：比较 q(A∩B) 与 q(A)、q(B)，判定双因子增强/非线性增强/独立/减弱等类型。

因变量 Y 取六期土地利用变化频次（0..5），在栅格网格上抽样（种子取自 config）。数据缺失即退出。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import numpy as np
import pandas as pd
import rasterio

from common.io import (
    CLASS_CODES,
    EPOCHS,
    FACTORS,
    ensure_dir,
    load_config,
    require,
)


def _factor_paths(cfg: dict) -> dict[int, Path]:
    """七因子 → 栅格路径（因子 1/2 来自 DEM/坡度，其余来自 factors_dir）。"""
    factors_dir = Path(cfg["paths"]["factors_dir"])
    m = {
        1: Path(cfg["paths"]["dem_mosaic"]),       # 高程
        2: Path(cfg["paths"]["slope"]),             # 坡度
        3: factors_dir / "dist_river.tif",          # 距河流距离
        4: factors_dir / "dist_road.tif",           # 距道路距离
        5: factors_dir / "pop_density.tif",         # 人口密度
        6: factors_dir / "gdp_density.tif",         # GDP密度
        7: factors_dir / "nightlight.tif",          # 夜间灯光
    }
    return m


def _change_frequency(classified_dir: Path) -> tuple[np.ndarray, rasterio.Affine, int]:
    """六期地类变化频次（0..5），在存储 CRS 下计算。"""
    arrays, shape, transform, nodata = [], None, None, None
    for e in EPOCHS:
        p = require(classified_dir / f"{e}_landuse.tif", "先运行 02_classification/train_rf.py")
        with rasterio.open(p) as src:
            arr = src.read(1)
            if shape is None:
                shape, transform = arr.shape, src.transform
                nodata = src.nodata if src.nodata is not None else 255
        arrays.append(arr)
    stack = np.stack(arrays, axis=0)
    valid = np.all(stack != nodata, axis=0) & np.all(np.isin(stack, CLASS_CODES), axis=0)
    freq = sum((stack[i] != stack[i + 1]).astype(np.uint8) for i in range(len(EPOCHS) - 1))
    freq = np.where(valid, freq, nodata)
    return freq, transform, nodata


def _quantile_discretize(x: np.ndarray, bins: int) -> np.ndarray:
    """分位数离散化（重复分位点自动合并），返回分层编号。"""
    try:
        return pd.qcut(pd.Series(x), bins, labels=False, duplicates="drop").to_numpy().astype(int)
    except Exception:
        edges = np.quantile(x, np.linspace(0, 1, bins + 1))
        return np.digitize(x, edges[1:-1]).astype(int)


def _factor_q(y: np.ndarray, strata: np.ndarray) -> float:
    """因子探测 q 值：q = 1 − Σ_h(N_h·σ_h²)/(N·σ²)。"""
    sst = float(((y - y.mean()) ** 2).sum())
    if sst == 0:
        return float("nan")
    within = 0.0
    for h in np.unique(strata):
        yh = y[strata == h]
        within += float(((yh - yh.mean()) ** 2).sum())
    return 1.0 - within / sst


def _interaction_type(q_a: float, q_b: float, q_ab: float) -> str:
    """交互类型判定（王劲峰 2010）。"""
    if q_ab < min(q_a, q_b):
        return "非线性减弱"
    if min(q_a, q_b) <= q_ab <= max(q_a, q_b):
        return "单因子非线性减弱"
    if q_ab > max(q_a, q_b):
        return "双因子增强"
    return "未知"


def main() -> None:
    cfg = load_config()
    classified_dir = Path(cfg["paths"]["classified_dir"])
    gd_cfg = cfg["geodetector"]
    bins = int(gd_cfg["bins"])
    factors = [int(f) for f in gd_cfg["factors"]]
    n_samples = int(gd_cfg.get("samples", 5000))
    seed = int(cfg["simulation"]["random_seed"])

    y, transform, nodata = _change_frequency(classified_dir)
    h, w = y.shape
    valid_mask = y != nodata

    # 读取并抽样因子
    fp = _factor_paths(cfg)
    samples_xy = None
    X = np.zeros((n_samples, len(factors)), dtype=np.float64)
    Y = np.zeros(n_samples, dtype=np.float64)

    rng = np.random.default_rng(seed)
    # 在有效像元中随机抽样行列
    valid_idx = np.flatnonzero(valid_mask.ravel())
    if valid_idx.size < n_samples:
        raise SystemExit("数据缺口：有效像元少于抽样数，无法做地理探测器，获取方式见 docs/01_数据下载指南.md")
    chosen = rng.choice(valid_idx, size=n_samples, replace=False)
    rows, cols = chosen // w, chosen % w
    Y = y[rows, cols].astype(np.float64)

    for k, fid in enumerate(factors):
        p = require(fp[fid], f"因子 {FACTORS[fid]}")
        with rasterio.open(p) as src:
            arr = src.read(1).astype(np.float64)
            if arr.shape != (h, w):
                raise SystemExit(
                    f"数据缺口：因子 {FACTORS[fid]} 网格与分类栅格不一致，需统一重采样，"
                    f"获取方式见 docs/01_数据下载指南.md"
                )
            nd = src.nodata
        vals = arr[rows, cols]
        vals = np.where(vals == nd, np.nan, vals) if nd is not None else vals
        X[:, k] = np.nan_to_num(vals, nan=np.nanmedian(vals))

    # 因子探测
    q_values = {}
    strata_map = {}
    for k, fid in enumerate(factors):
        s = _quantile_discretize(X[:, k], bins)
        strata_map[fid] = s
        q_values[fid] = _factor_q(Y, s)
        print(f"因子 {FACTORS[fid]}: q = {q_values[fid]:.4f}")

    # 交互探测
    inter_rows = []
    for i in range(len(factors)):
        for j in range(i + 1, len(factors)):
            fa, fb = factors[i], factors[j]
            s_ab = strata_map[fa] * 100 + strata_map[fb]
            q_ab = _factor_q(Y, s_ab)
            qa, qb = q_values[fa], q_values[fb]
            t = _interaction_type(qa, qb, q_ab)
            inter_rows.append({
                "factor_a": FACTORS[fa], "factor_b": FACTORS[fb],
                "q_a": round(qa, 4), "q_b": round(qb, 4),
                "q_ab": round(q_ab, 4), "type": t,
            })

    result_dir = ensure_dir(Path(cfg["paths"]["result_dir"]) / "geodetector")
    factor_df = pd.DataFrame(
        [{"factor": FACTORS[f], "q": round(q_values[f], 4)} for f in factors]
    ).sort_values("q", ascending=False)
    factor_df.to_csv(result_dir / "factor_detector.csv", index=False, encoding="utf-8-sig")
    inter_df = pd.DataFrame(inter_rows)
    inter_df.to_csv(result_dir / "interaction_detector.csv", index=False, encoding="utf-8-sig")
    (result_dir / "geodetector.json").write_text(
        json.dumps({"factors": factor_df.to_dict("records"),
                    "interactions": inter_rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"地理探测器结果：{result_dir}")


if __name__ == "__main__":
    main()
