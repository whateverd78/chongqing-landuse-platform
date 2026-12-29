# -*- coding: utf-8 -*-
"""区县专题地图接口：38 区县土地面积/六类面积/POI/人口/GDP。

数据由 analysis/05_export/build_district_profiles.py 从真实数据预计算，
接口只读本地 JSON；无文件返回空数据，绝不编造。
"""
import json
from pathlib import Path

from flask import Blueprint, jsonify

district_bp = Blueprint("district", __name__, url_prefix="/api/district")


@district_bp.get("/profiles")
def profiles():
    p = Path(__file__).resolve().parents[1] / "static" / "districts" / "profiles.json"
    if not p.exists():
        return jsonify({"items": [], "note": "区县专题数据尚未生成，请先运行 build_district_profiles.py"})
    try:
        return jsonify(json.loads(p.read_text(encoding="utf-8")))
    except Exception as e:
        return jsonify({"items": [], "note": f"区县专题数据读取失败：{e}"})
