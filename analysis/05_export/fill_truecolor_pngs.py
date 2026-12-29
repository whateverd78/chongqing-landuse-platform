# -*- coding: utf-8 -*-
"""快速修复 Landsat 真彩色概览：用其他年份补掉纯黑条带/亮白斑（仅展示层）。"""
from pathlib import Path
import numpy as np
from PIL import Image

DIR = Path(__file__).resolve().parents[2] / "backend" / "app" / "static" / "layers"
YEARS = [2000, 2005, 2010, 2015, 2020, 2025]
imgs = {}
for y in YEARS:
    imgs[y] = np.array(Image.open(DIR / f"landsat_{y}.png").convert("RGBA"))
for y in YEARS:
    a = imgs[y].copy()
    rgb = a[..., :3].astype(np.int16)
    bad = (a[..., 3] == 0) | (rgb.max(axis=2) < 30) | (rgb.min(axis=2) > 230)
    filled = ~bad
    for ref in [2020, 2015, 2010, 2005, 2000, 2025]:
        if ref == y:
            continue
        r = imgs[ref]
        rrgb = r[..., :3].astype(np.int16)
        rbad = (r[..., 3] == 0) | (rrgb.max(axis=2) < 30) | (rrgb.min(axis=2) > 230)
        take = (~filled) & (~rbad)
        a[take, :3] = r[take, :3]
        filled |= take
    a[..., 3] = np.where(filled, 255, 0).astype(np.uint8)
    Image.fromarray(a, "RGBA").save(DIR / f"landsat_{y}.png", optimize=True)
    print(y, "remaining holes", int((~filled).sum()))
