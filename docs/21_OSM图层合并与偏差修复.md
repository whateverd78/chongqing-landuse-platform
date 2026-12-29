# 21 · OSM 系列图层偏差修复与合并（2026-12-26）

## 一、用户反馈

刷新后 CLCD/Globe 等栅格图层与行政边界已基本对齐，但 **OSM 系列（道路/POI/地名/水系）** 仍明显错位；同时希望把同一 2026-12-24 快照的四个 OSM 专题合并为一个数据图层，用按钮切换，像其他图层的年份按钮一样。

## 二、OSM 偏差原因

在 `analysis/05_export/export_layers.py` 的 `osm_png()` 中：

```python
fig = plt.figure(figsize=(14, 11.56), dpi=100)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_axis_off()
ax.set_xlim(bounds[0], bounds[2]); ax.set_ylim(bounds[1], bounds[3])
gdf.plot(ax=ax, ...)
```

GeoPandas 的 `plot()` 会把 axes 的 aspect 改为 **equal**，并自动缩窄 axes 位置：

- 实际 axes 宽约 **0.8646**，左右各留约 6.8% 空白（x 起点约 0.0677）；
- 但图层元数据仍然声明 `extent4490 = 整幅 bounds`、`width = 1400`；
- 图片被 ImageStatic 按整幅经纬度范围叠加后，OSM 要素被**水平压缩到中间约 86%**，向外看就是“OSM 系列整体偏移”。

另外，之前所有 ImageStatic 的投影问题（等经纬度 PNG 被当作 EPSG:3857 线性拉伸）也已统一修复，但对 OSM 来说，axes 被缩窄是更直接的原因。

## 三、修复

### 1. 重绘 OSM 四个 PNG

在 `osm_png()` 以及本次重绘脚本中，GDF 绘图后强制：

```python
ax.set_aspect("auto")
ax.set_position([0, 0, 1, 1])
ax.set_xlim(bounds[0], bounds[2])
ax.set_ylim(bounds[1], bounds[3])
```

重绘后 alpha 范围已接近整幅画布（例如 `osm_roads` alpha x 范围约 5–1395，而不是只占中间区域）。

已有 OSM PNG 由 `analysis/05_export/fix_osm_layers.py` 重绘；`export_layers.py` 也已同步修复，后续重跑不会再犯。

### 1.1 缓存处理

- OSM 图片 URL 增加 `?v=20261226`，避免浏览器继续使用修复前的旧 `osm_*.png`；
- `/api/layers` 请求增加时间戳参数，避免旧的图层目录（仍为 4 个 OSM 组）被缓存；
- 上层仍是上一轮已加的 `/api/overviews/boundary` no-store 处理。

### 2. 合并为一个 OSM 图层组

目录从 4 个 OSM 组改为 1 个组：

- `id: osm`
- `label: OSM 道路 / POI / 地名 / 水系（2026-12-24）`
- `years: [2025]`
- `variants`：
  - `roads` → 道路
  - `poi` → POI
  - `places` → 地名
  - `waterways` → 水系
- 四个 item 的 `group` 改为 `osm`，并带 `variant` 字段。

前端 `LayerSwitcher` 增加“图层类型”按钮行：

- 选择 OSM 组后，在“时相/年份（2025）”下方出现 **道路 / POI / 地名 / 水系** 四个按钮；
- 点击按钮切换 `activeVariant`，从而切换 `currentLayer` 和地图图层；
- 不改变全局年份选择（仍是 2025；OSM 实际为 2026-12-24 快照，注记中说明）。

当前目录：**11 组 / 48 项**（原 14 组 / 48 项，OSM 四组合并为一组）。

## 四、验证

- `/api/layers`：`osm` 组含 4 个 variants；4 个 item 的 group 均为 `osm`；
- OSM PNG alpha bbox 接近整幅画布；
- `npm run build` 通过；
- 图层仍使用 EPSG:4326 源投影 → OpenLayers 自动重投影到 EPSG:3857（与上一轮 `ImageStatic` 修复一致）。

## 五、说明

- OSM 是 **2026-12-24 现状快照**，仍然不是 2000–2025 历史逐年数据；四个专题共用同一快照，所以合并后只有 2025 一个年份按钮 + 四个专题按钮；
- 道路/POI/地名/水系是同一数据源的不同专题，不是四个不同年份；
- 相关脚本：
  - `analysis/05_export/fix_osm_layers.py`（本次重绘与合并）
  - `analysis/05_export/export_layers.py`（已修复生成逻辑）
  - `frontend/src/components/LayerSwitcher.vue`（variants 按钮）
  - `frontend/src/views/OneMapView.vue`（activeVariant 状态）
