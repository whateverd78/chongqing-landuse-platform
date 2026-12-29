# -*- coding: utf-8 -*-
"""PLUS 风格土地利用情景模拟（LEAS + CARS 简化框架）。

文献依据：Liang et al. (2021) "Understanding the drivers of sustainable land expansion
using a patch-generating land use simulation (PLUS) model: A case study in Wuhan, China",
Computers, Environment and Urban Systems (CEUS)。PLUS = LEAS（用地扩张分析策略，随机森林
估计各类扩张概率）+ CARS（基于多类型随机种子的 CA，引入邻域、惯性、转换成本与随机轮盘）。

本工程实现（可运行、参数依赖真实历史栅格）：
- LEAS：以 2020→2025 历史转移中的「发生扩张的像元」为训练样本，用随机森林对七驱动因子
  拟合各像元扩张为各类的概率（predict_proba），得到扩张概率面 P_dev；
- CARS：以建设用地(50)扩张为主过程，叠加邻域效应 Ω、需求惯性 inertia、情景转换成本 cost，
  并用随机轮盘逐像元分配，迭代至 2030 年（config ``simulation.target_year``）。

与论文原版的实现差异（务必知悉）：
1. 本框架为单类（建设用地）主导的 CA，未实现论文的「多类型同时竞争 + 斑块生成(阈值衰减)」
   完整机制；其余地类在模拟期内保持 2025 基期不变（净变化集中在建设用地）。
2. 邻域窗口固定 3×3（config ``simulation.neighborhood``），未做自适应窗口。
3. 转换成本矩阵按情景以标量权重近似，未做逐类对逐类的完整成本表。
4. 需求规模由历史扩张速率外推 + 情景乘数近似，未接入人口/经济需求量模型。

数据缺失即退出，绝不生成假模拟结果。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import numpy as np
import rasterio
from scipy.ndimage import convolve
from sklearn.ensemble import RandomForestClassifier

from common.io import (
    CLASS_CODES,
    CRS_GEO,
    FACTORS,
    SCENARIOS,
    ensure_dir,
    load_config,
    require,
    write_raster,
)

# 建设用地编码（PLUS 情景模拟的主扩张地类）
_BUILTUP = 50

# 情景对建设用地扩张需求的乘数（简化：保护类情景抑制城市蔓延）
_SCENARIO_DEMAND_SCALE = {
    "natural": 1.0,
    "farmland": 0.8,     # 耕地保护：建设用地扩张放缓
    "ecological": 0.7,   # 生态优先：建设用地扩张进一步放缓
}

# 情景下「源类转出」的转换成本（值<1 表示该类转出被抑制）
_SCENARIO_SOURCE_COST = {
    "natural": {},
    "farmland": {10: 0.3},              # 保护耕地：耕地转出代价高
    "ecological": {20: 0.3, 40: 0.2},   # 生态优先：林地/水域转出代价高
}


def _factor_paths(cfg: dict) -> dict[int, Path]:
    factors_dir = Path(cfg["paths"]["factors_dir"])
    return {
        1: Path(cfg["paths"]["dem_mosaic"]),
        2: Path(cfg["paths"]["slope"]),
        3: factors_dir / "dist_river.tif",
        4: factors_dir / "dist_road.tif",
        5: factors_dir / "pop_density.tif",
        6: factors_dir / "gdp_density.tif",
        7: factors_dir / "nightlight.tif",
    }


def _read_stack_aligned(paths: list[Path], ref_shape, ref_transform, nodata):
    """读取因子栅格，校验与分类栅格同网格，返回 (n,h,w) 的 float32 数组。

    预分配 + float32，降低 16GB 机器的内存峰值；中位数填充与 float64 结果一致到
    可用精度（因子为 DEM/距离/密度，float32 足够）。
    """
    stack = np.empty((len(paths), *ref_shape), dtype=np.float32)
    for i, p in enumerate(paths):
        with rasterio.open(p) as src:
            arr = src.read(1).astype(np.float32)
            if arr.shape != ref_shape:
                raise SystemExit(
                    f"数据缺口：因子 {p.name} 网格与分类栅格不一致，需统一重采样，"
                    f"获取方式见 docs/01_数据下载指南.md"
                )
            nd = src.nodata
        arr = np.where(arr == nd, np.nan, arr) if nd is not None else arr
        stack[i] = arr
    # 用各因子中位数填充 NaN
    for k in range(stack.shape[0]):
        med = np.nanmedian(stack[k])
        stack[k] = np.where(np.isnan(stack[k]), med, stack[k])
    return stack


def _leas_expansion_probability(factor_stack, change_labels, clf):
    """LEAS：分块输出全栅格扩张概率 P_dev (h,w,n_classes)，float32。

    分块只生成当前块的 flat 与 proba，避免 13 特征 × 1 亿像元级别的整幅拷贝。
    """
    n_f, h, w = factor_stack.shape
    P = np.zeros((h, w, len(CLASS_CODES)), dtype=np.float32)
    classes = list(clf.classes_)
    idx = {c: i for i, c in enumerate(CLASS_CODES)}
    chunk_rows = 512
    for r0 in range(0, h, chunk_rows):
        r1 = min(h, r0 + chunk_rows)
        block = factor_stack[:, r0:r1, :]
        flat = block.transpose(1, 2, 0).reshape(-1, n_f)
        proba = clf.predict_proba(flat)
        for k, c in enumerate(classes):
            if c in idx:
                P[r0:r1, :, idx[c]] = proba[:, k].reshape(r1 - r0, w)
    return P


def _leas_builtup_probability(factor_stack, clf, chunk_rows: int = 512):
    """只输出建设用地（50）的扩张概率，避免保存六类全量概率图。"""
    n_f, h, w = factor_stack.shape
    out = np.zeros((h, w), dtype=np.float32)
    classes = list(clf.classes_)
    if _BUILTUP not in classes:
        raise SystemExit("数据缺口：LEAS 训练样本中没有建设用地，无法生成情景；请检查 2020/2025 分类与样本")
    k = classes.index(_BUILTUP)
    for r0 in range(0, h, chunk_rows):
        r1 = min(h, r0 + chunk_rows)
        block = factor_stack[:, r0:r1, :]
        flat = block.transpose(1, 2, 0).reshape(-1, n_f)
        proba = clf.predict_proba(flat)
        out[r0:r1, :] = proba[:, k].reshape(r1 - r0, w)
    return out


def _cars_simulate(base: np.ndarray, p_builtup: np.ndarray, demand: int,
                   iterations: int, seed: int, source_cost: dict, nodata: int,
                   neighborhood: int = 3) -> np.ndarray:
    """CARS：建设用地扩张 CA 主循环，返回模拟后的分类栅格。"""
    arr = base.copy()
    valid = arr != nodata
    k = neighborhood // 2
    kernel = np.ones((neighborhood, neighborhood), dtype=np.float64)
    kernel[k, k] = 0  # 邻域不含自身
    rng = np.random.default_rng(seed)
    per_iter = max(1, demand // iterations)
    initial_builtup = int(((arr == _BUILTUP) & valid).sum())
    target_builtup = initial_builtup + int(demand)

    for it in range(iterations):
        current = int(((arr == _BUILTUP) & valid).sum())
        remaining = target_builtup - current
        if remaining <= 0:
            break
        # 邻域效应：建设用地在 3×3 邻域中的密度
        builtup_mask = (arr == _BUILTUP).astype(np.float64)
        neigh = convolve(builtup_mask, kernel, mode="constant", cval=0.0) / (kernel.sum())
        # 惯性系数：按完成进度调节（进度不足则放大，过剩则缩小）
        progress = (current - initial_builtup) / demand if demand else 1.0
        inertia = 1.0 + (1.0 - progress)
        # 综合概率 = 扩张概率 × 邻域 × 惯性 × 源类转换成本
        P = p_builtup * (1.0 + neigh) * inertia
        for src, cost in source_cost.items():
            P = np.where(arr == src, P * cost, P)
        # 候选：非建设用地、非 nodata
        cand = valid & (arr != _BUILTUP) & (P > 0)
        if not np.any(cand):
            break
        # 随机轮盘：在候选像元中按 P 概率抽取。
        # 用系统 PPS 抽样代替 rng.choice(90M 候选, p=...)，避免每轮构造超大累积表
        # 并显著减少 50 轮 CARS 的时间；n_pick 远小于候选数。
        idxs = np.flatnonzero(cand.ravel())
        probs = P.ravel()[idxs].astype(np.float64)
        total = float(probs.sum())
        if total <= 0:
            break
        probs /= total
        n_pick = min(per_iter, len(idxs))
        cum = np.cumsum(probs)
        positions = (rng.random() + np.arange(n_pick)) / n_pick
        local = np.searchsorted(cum, positions, side="right")
        local = np.clip(local, 0, len(idxs) - 1)
        picked = np.unique(idxs[local])
        if len(picked) < n_pick:  # 极小概率导致重复时，用剩余候选补齐
            rest = np.setdiff1d(idxs, picked, assume_unique=False)
            if len(rest):
                extra = rng.choice(rest, size=min(n_pick - len(picked), len(rest)), replace=False)
                picked = np.concatenate([picked, extra])
        flat_arr = arr.ravel()
        flat_arr[picked] = _BUILTUP
        arr = flat_arr.reshape(arr.shape)
    return arr


def main() -> None:
    cfg = load_config()
    classified_dir = Path(cfg["paths"]["classified_dir"])
    sim_cfg = cfg["simulation"]
    base_year = int(sim_cfg["base_year"])
    calib_year = base_year - 5  # 用前一期做标定（2020→2025）
    target_year = int(sim_cfg["target_year"])

    base_path = require(classified_dir / f"{base_year}_landuse.tif", "先运行 02_classification/train_rf.py")
    calib_path = require(classified_dir / f"{calib_year}_landuse.tif", "先运行 02_classification/train_rf.py")

    with rasterio.open(base_path) as src:
        base = src.read(1).astype(np.int16)
        transform, crs = src.transform, src.crs
        nodata = src.nodata if src.nodata is not None else 255
    with rasterio.open(calib_path) as src:
        calib = src.read(1).astype(np.int16)

    valid = np.isin(base, CLASS_CODES) & np.isin(calib, CLASS_CODES)
    seed = int(sim_cfg["random_seed"])

    # ---------- LEAS：训练随机森林（扩张像元 → 目标类） ----------
    fp = _factor_paths(cfg)
    factor_ids = [1, 2, 3, 4, 5, 6, 7]
    factor_stack = _read_stack_aligned(
        [require(fp[f], f"因子 {FACTORS[f]}") for f in factor_ids],
        base.shape, transform, nodata,
    )
    # 扩张像元：2020→2025 发生地类转换的像元，标签为目标类
    changed = valid & (base != calib)
    X_train = factor_stack.transpose(1, 2, 0).reshape(-1, len(factor_ids))[changed.ravel()]
    y_train = base.ravel()[changed.ravel()]
    if len(y_train) < 100:
        raise SystemExit(
            "数据缺口：历史扩张像元过少（<100），无法标定 LEAS 随机森林，"
            "获取方式见 docs/01_数据下载指南.md"
        )
    # 拟合前对变化像元做固定随机抽样与较浅树约束：原始 350 万样本 × 500 棵深树
    # 在 15.8GB 机器上实测 OOM；这里只降低 LEAS 训练规模，不改变 2020→2025 真实转移与因子。
    max_train = int(sim_cfg.get("leas_max_train", 250000))
    n_changed = int(changed.sum())
    if len(y_train) > max_train:
        rng_sub = np.random.default_rng(seed)
        pick = rng_sub.choice(len(y_train), size=max_train, replace=False)
        X_train = X_train[pick]
        y_train = y_train[pick]
        print(f"LEAS 训练抽样：{max_train} / {n_changed}（非正式版内存/时间约束）", flush=True)
    clf = RandomForestClassifier(
        n_estimators=int(sim_cfg.get("leas_n_estimators", 120)),
        max_depth=sim_cfg.get("leas_max_depth", 18),
        min_samples_leaf=int(sim_cfg.get("leas_min_samples_leaf", 10)),
        random_state=seed,
        n_jobs=-1,
    )
    clf.fit(X_train, y_train)

    # 历史建设用地扩张需求（2020→2025 新增建设用地像元数），外推至 2025→2030。
    # 先算需求，再释放标定/训练大数组，避免 CARS 阶段与 7 因子全幅同时驻留。
    hist_gain = int(((base == _BUILTUP) & (calib != _BUILTUP) & valid).sum())
    demand_base = int(hist_gain * (target_year - base_year) / (base_year - calib_year))
    del X_train, y_train, calib, valid, changed

    # 只保留建设用地扩张概率（CARS 只用这一类；其余 5 类概率不落盘）
    p_builtup = _leas_builtup_probability(factor_stack, clf)
    del factor_stack, clf

    # ---------- CARS：逐情景模拟 ----------
    sim_dir = ensure_dir(Path(cfg["paths"]["result_dir"]) / "simulation")
    for sid, (name, label) in SCENARIOS.items():
        if name not in sim_cfg["scenarios"]:
            continue
        scale = _SCENARIO_DEMAND_SCALE.get(name, 1.0)
        cost = _SCENARIO_SOURCE_COST.get(name, {})
        demand = int(demand_base * scale)
        sim = _cars_simulate(
            base, p_builtup, demand, int(sim_cfg["iterations"]), seed, cost, nodata,
            int(sim_cfg["neighborhood"]),
        )
        out = sim_dir / f"landuse_{target_year}_{name}.tif"
        write_raster(out, sim.astype(np.uint8), transform, CRS_GEO, nodata=255, dtype="uint8")
        gain = int(((sim == _BUILTUP) & (base != _BUILTUP)).sum())
        print(f"情景[{label}]：建设用地新增 {gain} 像元 → {out}")


if __name__ == "__main__":
    main()
