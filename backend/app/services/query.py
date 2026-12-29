# -*- coding: utf-8 -*-
"""通用查询封装：参数解析 + 区县过滤 + 空数据兜底。

所有统计/分析接口统一走这里：
- district 参数省略或为空 → 全市（表中 district 列为 NULL），给出编码则按该区县过滤；
- 查询无记录时返回 {"data": [], "note": ...}，绝不伪造面积/q 值等数值；
- 数据库不可用时抛出的异常由 app 工厂的错误处理器转成 503。
"""
from flask import abort, request

# 表为空 / 数据尚未导入时的统一提示（与 docs/01_数据下载指南.md 对应）
EMPTY_NOTE = "数据尚未导入，见 docs/01_数据下载指南.md"


def optional_int(name, default=None):
    """读取可选整数参数：缺失/空返回 default，非整数直接 400。"""
    raw = (request.args.get(name) or "").strip()
    if raw == "":
        return default
    try:
        return int(raw)
    except ValueError:
        abort(400, description=f"参数 {name} 必须是整数，收到：{raw!r}")


def optional_str(name, default=None):
    """读取可选字符串参数：缺失/空返回 default。"""
    raw = (request.args.get(name) or "").strip()
    return raw if raw != "" else default


def district_filter(column):
    """按区县过滤：省略/空=全市（district IS NULL），否则精确匹配编码。"""
    code = optional_int("district")
    if code is None:
        return column.is_(None)
    return column == code


def empty_data():
    """空数据兜底响应体。"""
    return {"data": [], "note": EMPTY_NOTE}


def serialize_or_fallback(rows, to_dict):
    """有记录则序列化为列表，无记录则返回空数据兜底对象。"""
    if not rows:
        return empty_data()
    return [to_dict(row) for row in rows]
