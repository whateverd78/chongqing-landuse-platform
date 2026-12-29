# -*- coding: utf-8 -*-
"""语法自检：用 ast 只读解析全部 .py 文件（不生成 __pycache__，避免沙箱写权限干扰）。

用法：python scripts/check_syntax.py
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
bad = []
files = sorted(
    p for p in ROOT.rglob("*.py")
    if "__pycache__" not in str(p)
    and ".venv" not in p.parts           # 后端虚拟环境里的第三方包不参与自检
    and "node_modules" not in p.parts    # 前端依赖同理
)

for f in files:
    try:
        ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
    except SyntaxError as e:
        bad.append((str(f.relative_to(ROOT)), f"第 {e.lineno} 行: {e.msg}"))
    except Exception as e:  # noqa: BLE001
        bad.append((str(f.relative_to(ROOT)), f"{type(e).__name__}: {e}"))

print(f"TOTAL={len(files)} BAD={len(bad)}")
for rel, msg in bad:
    print(f"FAIL {rel}  ->  {msg}")
sys.exit(1 if bad else 0)
