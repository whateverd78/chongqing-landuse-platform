# -*- coding: utf-8 -*-
import sys
from openpyxl import load_workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
path = r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\code\docs\06_数据总账.xlsx"
wb = load_workbook(path)
ws = wb.worksheets[0]
# 14th column
header = "数据量（有效记录/像元）"
ws.cell(1, 14, header)
ws.cell(1, 14).font = Font(bold=True, color="FFFFFF")
ws.cell(1, 14).fill = PatternFill("solid", fgColor="1E3A5F")
ws.cell(1, 14).alignment = Alignment(wrap_text=True, vertical="center")
values = [
    "6期×6波段：有效像元值 3,595,919,598（35.96亿）；空间像元 599,319,933（5.99亿）；满幅栅格值 9,261,893,592（92.62亿）",
    "未下载（非必要）",
    "99,944,992 像元（9,994.5万）",
    "14789×17868=264,249,852 格点（未清洗，全幅）",
    "2 个模型（1×/25×），非分析栅格，不计入",
    "3期×99,944,992=299,834,976（29,983.5万）",
    "6期×99,283,250=595,699,500（59,569.95万）",
    "8期合计 76,027,165（7,602.7万）；每期约950–951.3万；目标2000–2025六期约57,037,244（5,703.7万，2025待补）",
    "未下载",
    "5期合计 555,141（55.5万；每期约11.1万）",
    "2025图层 10,922,443（1,092.2万）；原始矩阵 10,925,902×17年=185,740,334 数值；文件 1.66GB",
    "5期×10,975,895=54,879,475（5,487.9万）",
    "未整理",
    "缺口（0）",
    "3期×13,866,722=41,600,166（4,160.0万）",
    "2期×55,393,403=110,786,806（11,078.7万）",
    "17,768 要素（23 图层）",
    "1 要素",
    "38 要素",
    "未下载",
    "172,725 要素（道路157,191；POI7,757；地名3,670；水系4,107）",
    "未获取（FTP 3次超时，已放弃）",
    "未下载",
]
for i, v in enumerate(values, start=2):
    c = ws.cell(i, 14, v)
    c.alignment = Alignment(wrap_text=True, vertical="top")
ws.column_dimensions[get_column_letter(14)].width = 46
# new sheet summary
if "数据量核算" in wb.sheetnames:
    del wb["数据量核算"]
s = wb.create_sheet("数据量核算")
rows = [
    ["数据量核算（2026-12-26）", ""],
    ["统计口径", "栅格按有效像元/像元值计；矢量按要素计；未下载/缺口不估算；CNLUCC 2025 未到，仅列预计。"],
    ["CNLUCC 1km 每期", "约 950.0–951.3 万条（1km 有效像元）；2020 年 9,513,170 条"],
    ["CNLUCC 1980–2020 8期", "76,027,165 条（7,602.7 万条）"],
    ["CNLUCC 2000–2020 5期", "47,524,074 条（4,752.4 万条）"],
    ["CNLUCC 目标 2000–2025 六期", "约 57,037,244 条（5,703.7 万条；2025 待补，按 2020 规模预计）"],
    ["Landsat 六期", "有效像元值 3,595,919,598（35.96亿）；空间像元 599,319,933（5.99亿）"],
    ["CLCD 六期（重庆）", "595,699,500 像元（5.96亿）"],
    ["GlobeLand30 三期（重庆）", "299,834,976 像元（2.998亿）"],
    ["夜间灯光五期", "DMSP 3期 41,600,166 + NPP 2期 110,786,806 = 152,386,972（1.524亿）"],
    ["人口密度五期（重庆）", "54,879,475 像元（5,487.9万）"],
    ["GDP 实测五期（重庆）", "555,141 像元（55.5万）"],
    ["GDP 2025 SSP2（全国，备查）", "10,922,443 像元（1,092.2万）"],
    ["矢量要素合计", "190,532 要素（OSM 172,725 + GDB 17,768 + 边界 39）"],
    ["有效栅格记录合计", "按 Landsat 六波段展开 4,886,170,262（48.86亿）；按空间像元（Landsat 单波段）1,889,570,597（18.90亿）"],
    ["磁盘体积", "原始数据 23.20 GB + 清洗后的数据 39.40 GB = 62.60 GB（212+106 文件，含备份/中间件）"],
    ["量级判断", "亿级栅格记录、十万级矢量要素、62.6GB；CNLUCC 每期约 950 万条；满足并超过一般大数据本科毕设的百万/千万级数据量要求"],
]
for r in rows:
    s.append(r)
s["A1"].font = Font(bold=True, size=14)
s["A1"].fill = PatternFill("solid", fgColor="1E3A5F")
s["A1"].font = Font(bold=True, color="FFFFFF", size=14)
s.column_dimensions["A"].width = 30
s.column_dimensions["B"].width = 110
for row in s.iter_rows(min_row=2, max_row=s.max_row, max_col=2):
    for c in row:
        c.alignment = Alignment(wrap_text=True, vertical="top")
# CNLUCC per-period detail block
start = s.max_row + 2
s.cell(start, 1, "CNLUCC 1km 各期有效像元（条）")
s.cell(start, 1).font = Font(bold=True)
s.cell(start + 1, 1, "年份"); s.cell(start + 1, 2, "有效1km像元（条）")
cn = [(1980, 9501678), (1990, 9501464), (1995, 9499949), (2000, 9501407), (2005, 9502113), (2010, 9503116), (2015, 9504268), (2020, 9513170)]
for i, (y, v) in enumerate(cn, start=start + 2):
    s.cell(i, 1, y); s.cell(i, 2, v)
s.cell(start + 2 + len(cn), 1, "合计"); s.cell(start + 2 + len(cn), 2, sum(v for _, v in cn))
wb.save(path)
print("UPDATED", path)
