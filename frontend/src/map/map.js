/**
 * OpenLayers 地图封装。
 *
 * 结构：OSM 底图（开发期）+ 土地利用栅格图层 + 行政边界矢量 + 前端 SLD 样式 + 图例常量。
 *
 * 土地利用图层有两种模式（开关 USE_GEOSERVER）：
 * 1. USE_GEOSERVER = false（默认，无 Docker 回退）：使用后端 /api/overviews 提供的
 *    六期真彩色 PNG（ImageStatic，按 EPSG:3857 范围直接叠放），真实影像、零外部服务；
 * 2. USE_GEOSERVER = true（未来接 WMS）：GeoServer WMS 土地利用分类栅格，
 *    通过请求参数 SRS=EPSG:3857 让 GeoServer 将 CGCS2000 数据实时重投影到 Web Mercator。
 *
 * 坐标系说明：项目数据为 CGCS2000（EPSG:4490）。概览 PNG 按 EPSG:4490 网格生成，
 * 后端同时给出换算后的 EPSG:3857 范围（Mercator 下仍为矩形），供前端直接叠放。
 */
import Map from 'ol/Map.js'
import View from 'ol/View.js'
import TileLayer from 'ol/layer/Tile.js'
import ImageLayer from 'ol/layer/Image.js'
import VectorLayer from 'ol/layer/Vector.js'
import TileWMS from 'ol/source/TileWMS.js'
import ImageStatic from 'ol/source/ImageStatic.js'
import OSM from 'ol/source/OSM.js'
import VectorSource from 'ol/source/Vector.js'
import GeoJSON from 'ol/format/GeoJSON.js'
import { fromLonLat } from 'ol/proj.js'
import { defaults as defaultControls } from 'ol/control.js'
import ScaleLine from 'ol/control/ScaleLine.js'
import { Style, Fill, Stroke, Circle } from 'ol/style.js'

// ---------------------------------------------------------------------------
// 六类地类渲染色（视觉规范，固定；编码与名称与后端 /meta/classes 一致）。
// 仅作为「渲染规范」写死——任何面积/统计数值一律从后端 API 获取。
// ---------------------------------------------------------------------------
export const LANDUSE_CLASSES = [
  { code: '10', name: '耕地', color: '#FDE9A9' },
  { code: '20', name: '林地', color: '#1A9850' },
  { code: '30', name: '草地', color: '#A6D96A' },
  { code: '40', name: '水域', color: '#2166AC' },
  { code: '50', name: '建设用地', color: '#D73027' },
  { code: '60', name: '未利用地', color: '#BDBDBD' }
]

// 研究区中心（重庆市，经纬度），用于地图初始视野。
const CHONGQING_CENTER = [106.55, 29.56]

// GeoServer 图层命名约定：workspace:landuse_{epoch}。
// 实际发布名以后端 /geodata/layers 返回为准，可在此统一调整。
const GEO_WORKSPACE = 'cq'

/**
 * 土地利用图层模式开关：
 * false（默认）＝ 无 GeoServer 回退，用 /api/overviews 的 ImageStatic 真彩色概览；
 * true         ＝ 走 GeoServer WMS（需先按 docs/02_部署文档.md 发布六期分类栅格）。
 */
export const USE_GEOSERVER = false

/**
 * 天地图 token 配置项（预留）。
 * 填入天地图 key 后，将 createBaseLayer 里的 OSM 替换为天地图 XYZ 即可：
 *
 *   new XYZ({
 *     url: `https://t{0-7}.tianditu.gov.cn/img_w/wmts?SERVICE=WMTS&REQUEST=GetTile` +
 *          `&VERSION=1.0.0&LAYER=img&STYLE=default&TILEMATRIXSET=w&FORMAT=tiles` +
 *          `&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk=${TIANDITU_TOKEN}`,
 *     attributions: '天地图'
 *   })
 *
 * 说明：天地图「w」矩阵即 EPSG:3857，可直接替换 OSM；需影像叠加注记时再加一个 cia_w 层。
 */
export const TIANDITU_TOKEN = ''

/** 生成六类地类的前端 SLD（单行，避免 GET 参数过长）。 */
export function buildLanduseSLD(classes = LANDUSE_CLASSES) {
  const entries = classes
    .map(
      (c) =>
        `<ColorMapEntry color="${c.color}" quantity="${c.code}" label="${c.name}" opacity="0.9"/>`
    )
    .join('')
  return (
    `<StyledLayerDescriptor version="1.0.0" ` +
    `xmlns="http://www.opengis.net/sld" ` +
    `xmlns:ogc="http://www.opengis.net/ogc" ` +
    `xmlns:xlink="http://www.w3.org/1999/xlink">` +
    `<NamedLayer><Name>landuse</Name><UserStyle><FeatureTypeStyle><Rule>` +
    `<RasterSymbolizer><Opacity>0.85</Opacity><ColorMap>${entries}</ColorMap></RasterSymbolizer>` +
    `</Rule></FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>`
  )
}

/** 时相 → GeoServer 图层名。 */
export function epochLayerName(epoch) {
  return `${GEO_WORKSPACE}:landuse_${epoch}`
}

/**
 * 在线 OSM 底图开关：默认关闭，避免本地/受限网络下瓦片超时拖慢切图；
 * 专题图层全部为本地 PNG，仍可正常显示。需要网络底图时改为 true。
 */
export const USE_ONLINE_BASEMAP = false

/** 底图图层（在线 OSM；默认关闭，预留天地图 token 替换）。 */
export function createBaseLayer() {
  if (!USE_ONLINE_BASEMAP) return null
  return new TileLayer({
    source: new OSM()
  })
}

/** 土地利用 WMS 图层（按某时相）。 */
export function createLanduseLayer(epoch) {
  return new TileLayer({
    source: new TileWMS({
      url: '/geoserver/wms',
      params: {
        LAYERS: epochLayerName(epoch),
        TILED: true,
        FORMAT: 'image/png',
        // 让 GeoServer 将 CGCS2000(EPSG:4490) 数据重投影到 Web Mercator 供叠加
        SRS: 'EPSG:3857',
        // 前端动态样式；GeoServer 侧同名 SLD 样式的注册见 docs/02_部署文档.md
        SLD_BODY: buildLanduseSLD()
      },
      serverType: 'geoserver',
      transition: 0,
      crossOrigin: 'anonymous'
    }),
    opacity: 0.85
  })
}

/** 切换土地利用图层对应时相。 */
export function updateLanduseLayer(layer, epoch) {
  const source = layer.getSource()
  source.updateParams({
    LAYERS: epochLayerName(epoch),
    SLD_BODY: buildLanduseSLD()
  })
}

/**
 * 无 GeoServer 回退：由后端 /api/layers 的图层元数据创建 ImageStatic 图层。
 *
 * 关键：PNG 是在 EPSG:4490 经纬度网格上生成的“等经纬度”影像（像素 y 与纬度线性）。
 * 以前这里把 projection 写成 EPSG:3857、imageExtent 用 extent3857，OpenLayers 会把
 * 这张等经纬度图片线性拉伸到 Web Mercator 矩形，纬度方向不重采样；在 28–32°N 的
 * 4° 范围内会造成中部约 2 km 的非线性南北错位（南部误差小、北部误差大）。
 *
 * 现在把 source 声明为 EPSG:4326、imageExtent 用经纬度范围（CGCS2000 与 WGS84
 * 在该尺度上差异可忽略），让 OpenLayers 用 ReprojImage 正确重投影到 EPSG:3857，
 * 与行政边界/热点等 3857 矢量严格对齐。
 */
function overviewImageSource(item) {
  const extent = item.extent4490 || [
    item.top_left[0], item.top_left[1] - (item.height * Math.abs(item.resolution[1])),
    item.top_left[0] + (item.width * item.resolution[0]), item.top_left[1]
  ]
  return new ImageStatic({
    url: item.url,
    projection: 'EPSG:4326',
    imageExtent: extent,
    imageSize: [item.width, item.height]
  })
}

export function createLanduseOverviewLayer(item) {
  return new ImageLayer({ source: overviewImageSource(item), opacity: 1 })
}

/** 切换概览图层对应时相（重建 source，参数简单可靠）。 */
export function updateLanduseOverviewLayer(layer, item) {
  layer.setSource(overviewImageSource(item))
}

/**
 * 行政边界矢量图层（GeoJSON，EPSG:4326）。
 * url 指向后端 /api/overviews/boundary；加载失败返回 null（不阻塞地图）。
 */
export function createBoundaryLayer(url) {
  return fetch(url, { cache: 'no-store' })
    .then((res) => (res.ok ? res.json() : null))
    .then((geojson) => {
      if (!geojson || geojson.type !== 'FeatureCollection') return null
      const source = new VectorSource({
        features: new GeoJSON().readFeatures(geojson, {
          dataProjection: 'EPSG:4326',
          featureProjection: 'EPSG:3857'
        })
      })
      // 对齐版边界：outer=项目市级外轮廓（与数据掩膜一致）；internal=38 区县内部界线。
      // 外轮廓稍粗，内部界线细，避免旧版 38 区县整面外边界与数据边缘错位。
      const outerStyle = new Style({
        fill: new Fill({ color: 'rgba(33, 102, 172, 0.04)' }),
        stroke: new Stroke({ color: '#2166AC', width: 1.4 })
      })
      const internalStyle = new Style({
        stroke: new Stroke({ color: '#2166AC', width: 0.75 })
      })
      const style = (feature) => (feature.get('kind') === 'internal' ? internalStyle : outerStyle)
      return new VectorLayer({ source, style })
    })
    .catch((e) => {
      console.error('加载行政边界失败：', e)
      return null
    })
}

/**
 * 由 GeoJSON（热点等，数据坐标系 CGCS2000/EPSG:4490）创建矢量图层。
 * 传入 GeoJSON 需为 FeatureCollection；featureProjection 统一到 EPSG:3857。
 */
export function createGeoJsonLayer(geojson, style) {
  const source = new VectorSource({
    features: new GeoJSON().readFeatures(geojson, {
      dataProjection: 'EPSG:4490',
      featureProjection: 'EPSG:3857'
    })
  })
  const defaultStyle = new Style({
    fill: new Fill({ color: 'rgba(215, 48, 39, 0.45)' }),
    stroke: new Stroke({ color: '#D73027', width: 1 }),
    image: new Circle({
      radius: 6,
      fill: new Fill({ color: '#D73027' }),
      stroke: new Stroke({ color: '#ffffff', width: 1 })
    })
  })
  return new VectorLayer({ source, style: style || defaultStyle })
}

/** 创建地图实例（含 OSM 底图 + 比例尺）。 */
export function createMap(target) {
  const map = new Map({
    target,
    controls: defaultControls().extend([new ScaleLine()]),
    view: new View({
      projection: 'EPSG:3857',
      center: fromLonLat(CHONGQING_CENTER),
      zoom: 8
    })
  })
  const baseLayer = createBaseLayer()
  if (baseLayer) map.addLayer(baseLayer)
  // 无在线底图时给地图容器一个稳定的浅灰背景，避免白屏闪烁
  map.getViewport().style.background = '#e8edf3'
  return map
}
