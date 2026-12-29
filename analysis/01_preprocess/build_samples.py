# -*- coding: utf-8 -*-
"""样本库建设：读取 ``samples.geojson`` 或原始标注点 → 7:3 切分为训练/验证集。

流程：
1. 优先读取 config ``paths.samples`` 指向的 ``samples.geojson``；
   不存在则从原始标注点（config ``paths.samples_raw`` 目录，或 raw_root/样本 约定路径）
   汇总矢量点文件，统一地类字段并落盘 ``samples.geojson``；
2. 校验：六类地类每类样本数 ≥ ``SAMPLE_PER_CLASS_MIN``（300），不足即退出；
3. 分层随机 7:3 切分（sklearn ``train_test_split`` 按类分层），输出 ``train.geojson``/``val.geojson``。

数据缺失即退出，绝不编造样本。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import geopandas as gpd
import pandas as pd
from sklearn.model_selection import train_test_split

from common.io import (
    CLASS_CODES,
    CLASS_NAMES,
    SAMPLE_PER_CLASS_MIN,
    TRAIN_VAL_SPLIT,
    ensure_dir,
    load_config,
    require,
)

# 候选地类字段（按优先级探测）
_CLASS_FIELD_CANDIDATES = ["class", "landuse", "lc", "类型", "地类", "landuse_code"]
# 原始点文件后缀
_VECTOR_SUFFIXES = (".geojson", ".json", ".shp", ".gpkg")

# 地类中文名 → 编码 的反查表
_NAME_TO_CODE = {v: k for k, v in CLASS_NAMES.items()}


def _find_class_field(gdf: gpd.GeoDataFrame) -> str:
    """从样本矢量里探测地类字段名，找不到则退出。"""
    for col in _CLASS_FIELD_CANDIDATES:
        if col in gdf.columns:
            return col
    raise SystemExit(
        f"数据缺口：样本矢量缺少地类字段（候选：{_CLASS_FIELD_CANDIDATES}），"
        f"获取方式见 docs/01_数据下载指南.md"
    )


def _to_class_code(value) -> int:
    """把地类值（编码或中文名）统一为编码；非法值退出。"""
    if isinstance(value, (int, float)) and int(value) in CLASS_CODES:
        return int(value)
    s = str(value).strip()
    if s in _NAME_TO_CODE:
        return _NAME_TO_CODE[s]
    if s.isdigit() and int(s) in CLASS_CODES:
        return int(s)
    raise SystemExit(
        f"数据缺口：样本地类值 {value!r} 无法映射到六类 {CLASS_CODES}，"
        f"获取方式见 docs/01_数据下载指南.md"
    )


def _collect_raw_samples(cfg: dict) -> gpd.GeoDataFrame:
    """汇总原始标注点目录下的所有矢量点。"""
    raw_dir = cfg["paths"].get("samples_raw")
    if raw_dir is None:
        raw_dir = cfg["paths"]["raw_root"] / "样本"
    raw_dir = Path(raw_dir)
    if not raw_dir.exists():
        raise SystemExit(
            f"数据缺口：需要样本矢量（{cfg['paths']['samples']} 或标注点目录 {raw_dir}），"
            f"获取方式见 docs/01_数据下载指南.md"
        )
    files = sorted(
        f for f in raw_dir.rglob("*") if f.suffix.lower() in _VECTOR_SUFFIXES
    )
    if not files:
        raise SystemExit(
            f"数据缺口：标注点目录 {raw_dir} 下没有矢量点文件，获取方式见 docs/01_数据下载指南.md"
        )
    frames = []
    for f in files:
        g = gpd.read_file(f)
        g = g[g.geometry.notna() & ~g.geometry.is_empty]
        g["class"] = g[_find_class_field(g)].map(_to_class_code)
        frames.append(g[["class", "geometry"]])
    return gpd.GeoDataFrame(pd.concat(frames, ignore_index=True), crs=frames[0].crs)


def main() -> None:
    cfg = load_config()
    samples_path = Path(cfg["paths"]["samples"])
    samples_dir = samples_path.parent

    # 1. 读取或构建 samples.geojson
    if samples_path.exists():
        gdf = gpd.read_file(samples_path)
        field = _find_class_field(gdf)
        gdf["class"] = gdf[field].map(_to_class_code)
        print(f"读取已有样本库：{samples_path}")
    else:
        gdf = _collect_raw_samples(cfg)
        ensure_dir(samples_dir)
        gdf.to_file(samples_path, driver="GeoJSON")
        print(f"由标注点构建样本库：{samples_path}")

    # 2. 每类 ≥ SAMPLE_PER_CLASS_MIN 校验
    counts = gdf["class"].value_counts()
    missing = [c for c in CLASS_CODES if counts.get(c, 0) < SAMPLE_PER_CLASS_MIN]
    if missing:
        detail = "、".join(f"{CLASS_NAMES[c]}({counts.get(c, 0)})" for c in missing)
        raise SystemExit(
            f"数据缺口：样本每类不足 {SAMPLE_PER_CLASS_MIN}，不足的类别为 {detail}；"
            f"需补充标注样本，获取方式见 docs/01_数据下载指南.md"
        )

    # 3. 分层 7:3 切分
    train, val = train_test_split(
        gdf,
        test_size=1 - TRAIN_VAL_SPLIT,
        stratify=gdf["class"],
        random_state=cfg["classification"]["random_state"],
    )
    train_out = samples_dir / "train.geojson"
    val_out = samples_dir / "val.geojson"
    train.to_file(train_out, driver="GeoJSON")
    val.to_file(val_out, driver="GeoJSON")

    print("切分完成：")
    print(f"  训练集 {len(train)} 条 → {train_out}")
    print(f"  验证集 {len(val)} 条 → {val_out}")
    for c in CLASS_CODES:
        print(f"  {CLASS_NAMES[c]:<6} 训练 {int((train['class'] == c).sum())} / 验证 {int((val['class'] == c).sum())}")


if __name__ == "__main__":
    main()
