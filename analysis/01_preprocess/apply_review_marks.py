# -*- coding: utf-8 -*-
"""T2b 核验结果落地：把 review.html 导出的 JSON 转成正式样本 GeoJSON 与 train/val。

门禁：必须全部 1800 条都为 confirmed/corrected，且无 skipped/pending；否则退出，不生成正式训练集。
用法：python analysis/01_preprocess/apply_review_marks.py --marks path/to/T2b_review_YYYY-MM-DD.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import geopandas as gpd
from shapely.geometry import Point

from common.io import CLASS_CODES, ensure_dir, load_config, require


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--marks", required=True, help="review.html 导出的 T2b JSON")
    args = ap.parse_args()
    cfg = load_config()
    marks_path = require(args.marks, "T2b 核验 JSON")
    manifest_path = require(
        Path(cfg["paths"]["samples"]).parent / "review_manifest.json",
        "T2a review_manifest.json",
    )
    marks = json.loads(marks_path.read_text(encoding="utf-8"))
    review = {s["id"]: s for s in marks.get("samples", [])}
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))["samples"]
    if len(manifest) != 1800:
        raise SystemExit(f"数据缺口：review_manifest 不是 1800 条（{len(manifest)}）")
    bad = []
    rows = []
    for s in manifest:
        m = review.get(s["id"])
        if not m or m.get("status") not in ("confirmed", "corrected") or m.get("final_class") not in CLASS_CODES:
            bad.append(s["id"]); continue
        rows.append({
            "id": s["id"], "class": int(m["final_class"]), "epoch": 2025,
            "split": s["split"], "lng": s["lng"], "lat": s["lat"],
            "source": f"T2b 人工核验（{marks.get('reviewer','')}；{m.get('status')}）",
        })
    if bad:
        raise SystemExit(
            f"T2b 未完成：{len(bad)} 条仍是 pending/skipped，不能把参考样本当人工真值。前几条：{bad[:10]}"
        )
    if not marks.get("reviewer"):
        raise SystemExit("T2b 缺核验人；请核验页填写姓名/学号后重新导出")
    out_dir = Path(cfg["paths"]["samples"]).parent
    ensure_dir(out_dir)
    gdf = gpd.GeoDataFrame(rows, geometry=[Point(r["lng"], r["lat"]) for r in rows], crs="EPSG:4490")
    gdf.to_file(out_dir / "samples.geojson", driver="GeoJSON")
    gdf[gdf["split"] == "train"].to_file(out_dir / "train.geojson", driver="GeoJSON")
    gdf[gdf["split"] == "val"].to_file(out_dir / "val.geojson", driver="GeoJSON")
    (out_dir / "review_accepted.json").write_text(json.dumps(marks, ensure_ascii=False, indent=2), encoding="utf-8")
    print("T2b 已落地：", len(gdf), "train", int((gdf.split == 'train').sum()), "val", int((gdf.split == 'val').sum()))


if __name__ == "__main__":
    main()
