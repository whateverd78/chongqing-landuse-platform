# -*- coding: utf-8 -*-
"""情景模拟接口：情景字典 / 模拟结果。

模拟结果来自数据库真实记录；表为空时返回空数据兜底（绝不伪造）。
"""
import json
from pathlib import Path

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import OperationalError, ProgrammingError

from app.extensions import db
from app.models import DictScenario, SimulationResult
from app.services import db_state, query

# 共享常量：情景、地类名称、目标年份
from analysis.common import constants

simulation_bp = Blueprint("simulation", __name__, url_prefix="/api/simulation")
_SCENARIO_DIR = Path(__file__).resolve().parents[1] / "static" / "scenarios"


def _local_layers():
    p = _SCENARIO_DIR / "scenarios.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


@simulation_bp.get("/layers")
def scenario_layers():
    """T5b/T6：本地 PLUS 2030 三情景变化图层清单（非正式/演示口径）。"""
    data = _local_layers()
    if not data:
        return jsonify([])
    return jsonify(data)


@simulation_bp.get("/scenarios")
def list_scenarios():
    """三情景字典（含描述）。"""
    rows = []
    if db_state.available():
        try:
            rows = db.session.scalars(
                db.select(DictScenario).order_by(DictScenario.id)
            ).all()
            db_state.mark_up()
        except (OperationalError, ProgrammingError):
            db_state.mark_down()
            rows = []
    if rows:
        return jsonify([
            {"id": r.id, "code": r.code, "name": r.name, "description": r.description}
            for r in rows
        ])
    return jsonify([
        {"id": sid, "code": code, "name": name, "description": None}
        for sid, (code, name) in constants.SCENARIOS.items()
    ])


@simulation_bp.get("/result")
def simulation_result():
    """某情景的目标年（2030）六类模拟面积。"""
    raw = request.args.get("scenario")
    scenario = None
    if raw is not None:
        raw = str(raw)
        if raw.lstrip("-").isdigit():
            scenario = int(raw)
        else:
            for sid, (code_, _name) in constants.SCENARIOS.items():
                if raw == code_:
                    scenario = sid
                    break

    stmt = db.select(SimulationResult).order_by(SimulationResult.class_)
    if scenario is not None:
        stmt = stmt.where(SimulationResult.scenario == scenario)
    # 仅取目标年（与 constants.TARGET_YEAR 一致）
    stmt = stmt.where(SimulationResult.target_year == constants.TARGET_YEAR)

    if not db_state.available():
        return jsonify(_local_result(raw))
    try:
        rows = db.session.scalars(stmt).all()
        db_state.mark_up()
    except (OperationalError, ProgrammingError):
        db_state.mark_down()
        return jsonify(_local_result(raw))
    if not rows:
        return jsonify(_local_result(raw))
    return jsonify(query.serialize_or_fallback(rows, _result_to_dict))


def _local_result(scenario):
    """数据库无记录时回退到 T4 PLUS 本地统计；无文件则返回空数据，绝不编造。"""
    data = _local_layers()
    if not data:
        return query.empty_data()
    stats = data.get("stats", {})
    if scenario is not None:
        # 前端可能传 code 或 id；统一成 scenario code
        code = None
        if str(scenario) in stats:
            code = str(scenario)
        else:
            for sid, (code_, _name) in constants.SCENARIOS.items():
                if scenario in (sid, code_):
                    code = code_
                    break
        stats = {code: stats.get(code, [])} if code else {}
    rows = []
    for code, items in stats.items():
        for r in items:
            rows.append({"scenario": code, "class": r["class"], "name": r["name"], "area_km2": r["area_km2"]})
    return rows


def _result_to_dict(r):
    return {
        "class": r.class_,
        "name": constants.CLASS_NAMES.get(r.class_, str(r.class_)),
        "area_km2": r.area_km2,
    }
