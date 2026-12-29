<template>
  <div ref="root" class="terrain-viewer" :class="{ 'is-fullscreen': isFullscreen, 'is-dark': isDark }">
    <div ref="stage" class="stage"></div>

    <div class="hud hud-top">
      <div class="hud-title">{{ label || '重庆地形图（3D 模型）' }} · {{ year }}</div>
      <div class="hud-sub">离线 3D · 30m DEM · CLCD 2000–2025 / GlobeLand30 2000/2010/2020 · 重庆行政边界 · OSM 标注</div>
    </div>

    <div class="hud hud-top-right">
      <button class="hud-btn" :class="{ active: exag === 1 }" @click="setExag(1)">1× 起伏</button>
      <button class="hud-btn" :class="{ active: exag === 25 }" @click="setExag(25)">25× 起伏</button>
      <button class="hud-btn" @click="resetView">复位</button>
      <button class="hud-btn" @click="toggleFullscreen">{{ isFullscreen ? '退出全屏' : '全屏' }}</button>
      <button class="hud-btn" :title="'背景色仅对 3D 地形生效'" @click="toggleTheme">{{ isDark ? '浅色背景' : '深色背景' }}</button>
    </div>

    <div class="hud hud-bottom">
      <div class="hud-row">
        <button class="hud-btn" @click="setTopView">俯视</button>
        <label class="hud-slider">倾角 <input v-model.number="tilt" type="range" min="1" max="85" @input="applyTilt" /><span>{{ tilt }}°</span></label>
        <select v-model="coverMode" class="hud-select" @change="applyCover">
          <option value="clcd">地表覆盖 · CLCD {{ year }}</option>
          <option value="globe">地表覆盖 · GlobeLand30（2000/2010/2020）</option>
          <option value="terrain">地形底色 + 晕渲</option>
        </select>
        <span v-if="globeFallbackNote" class="hud-tip inline">{{ globeFallbackNote }}</span>
      </div>
      <div class="hud-row">
        <label class="hud-check"><input v-model="showBoundary" type="checkbox" @change="applyVisibility" /> 行政边界</label>
        <label class="hud-check"><input v-model="showLabels" type="checkbox" @change="applyVisibility" /> OSM 标注</label>
        <label class="hud-check" :class="{ disabled: !isDark }"><input v-model="showStars" type="checkbox" :disabled="!isDark" @change="applyVisibility" /> 星空（深色）</label>
        <button class="hud-btn" :class="{ active: measureMode }" @click="toggleMeasure">测距</button>
        <button class="hud-btn" @click="capture">截图</button>
        <span class="hud-tip">左键旋转 · 右键平移 · 滚轮缩放</span>
      </div>
    </div>

    <div class="readout">
      <div class="readout-main">{{ readout.title }}</div>
      <div class="readout-sub">{{ readout.sub }}</div>
    </div>

    <div v-if="loading" class="viewer-loading">正在加载高分辨率地形（768×729）…</div>
    <div v-if="error" class="viewer-error">{{ error }}</div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { CSS2DRenderer, CSS2DObject } from 'three/examples/jsm/renderers/CSS2DRenderer.js'
import { LineSegments2 } from 'three/examples/jsm/lines/LineSegments2.js'
import { LineSegmentsGeometry } from 'three/examples/jsm/lines/LineSegmentsGeometry.js'
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js'

const props = defineProps({
  label: { type: String, default: '重庆地形图（3D 模型）' },
  year: { type: Number, default: 2025 }
})
const emit = defineEmits(['legend-change'])

const CLASSES = [
  { code: 10, name: '耕地', color: '#FDE9A9' },
  { code: 20, name: '林地', color: '#1A9850' },
  { code: 30, name: '草地', color: '#A6D96A' },
  { code: 40, name: '水域', color: '#2166AC' },
  { code: 50, name: '建设用地', color: '#D73027' },
  { code: 60, name: '未利用地', color: '#BDBDBD' }
]
const BASE = '/static/terrain3d'

const root = ref(null)
const stage = ref(null)
const loading = ref(true)
const error = ref('')
const isFullscreen = ref(false)
const exag = ref(1)
const tilt = ref(32)
const coverMode = ref('clcd')
const showBoundary = ref(true)
const showLabels = ref(true)
const showStars = ref(false)
const isDark = ref(false)
const measureMode = ref(false)
const readout = reactive({ title: '中心高程 —', sub: '移动鼠标查看坐标与高程' })

let renderer = null
let labelRenderer = null
let scene = null
let camera = null
let controls = null
let raf = null
let resizeObserver = null
let disposed = false
let meta = null
let heights = null
let terrainMesh = null
let terrainGroup = null
let labelsGroup = null
let boundaryGroup = null
let starsGroup = null
let lineMaterials = []
let cityMaterial = null
let districtMaterial = null
let labelEntries = []
let lastDeclutter = 0
let textures = {}
let raycaster = null
let pointerMoveHandler = null
let pointerLeaveHandler = null
let measureClickHandler = null
let lastPick = 0
let measureGroup = null

const globeYear = computed(() => {
  const years = (meta && meta.globeYears) || [2000, 2010, 2020]
  if (years.includes(props.year)) return props.year
  const earlier = years.filter((y) => y < props.year)
  return earlier.length ? earlier[earlier.length - 1] : years[years.length - 1]
})

const globeFallbackNote = computed(() => {
  if (coverMode.value !== 'globe') return ''
  return globeYear.value === props.year ? '' : `GlobeLand30 无 ${props.year} 年，使用 ${globeYear.value} 年`
})
let measurePoints = []
let measureLine = null
let measureLabel = null

function worldPosFromLonLat(lon, lat) {
  const [w, s, e, n] = meta.bounds
  const x = ((lon - w) / (e - w) - 0.5) * meta.worldWidth
  const z = ((n - lat) / (n - s) - 0.5) * meta.worldDepth
  return { x, z }
}

function lonLatFromWorld(x, z) {
  const [w, s, e, n] = meta.bounds
  const lon = w + (x / meta.worldWidth + 0.5) * (e - w)
  const lat = n - (z / meta.worldDepth + 0.5) * (n - s)
  return { lon, lat }
}

function heightAtLonLat(lon, lat) {
  if (!heights || !meta) return 0
  const [w, s, e, n] = meta.bounds
  const fc = Math.max(0, Math.min(meta.cols - 1, ((lon - w) / (e - w)) * (meta.cols - 1)))
  const fr = Math.max(0, Math.min(meta.rows - 1, ((n - lat) / (n - s)) * (meta.rows - 1)))
  const c0 = Math.floor(fc), r0 = Math.floor(fr)
  const c1 = Math.min(meta.cols - 1, c0 + 1), r1 = Math.min(meta.rows - 1, r0 + 1)
  const tx = fc - c0, ty = fr - r0
  const h00 = heights[r0 * meta.cols + c0], h10 = heights[r0 * meta.cols + c1]
  const h01 = heights[r1 * meta.cols + c0], h11 = heights[r1 * meta.cols + c1]
  const h = (h00 * (1 - tx) + h10 * tx) * (1 - ty) + (h01 * (1 - tx) + h11 * tx) * ty
  return (h - meta.heightMin) * meta.verticalUnit
}

function buildTerrain() {
  const cols = meta.cols, rows = meta.rows
  const positions = new Float32Array(cols * rows * 3)
  const uvs = new Float32Array(cols * rows * 2)
  let p = 0, q = 0
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      positions[p++] = (c / (cols - 1) - 0.5) * meta.worldWidth
      positions[p++] = (heights[r * cols + c] - meta.heightMin) * meta.verticalUnit
      positions[p++] = (r / (rows - 1) - 0.5) * meta.worldDepth
      uvs[q++] = c / (cols - 1)
      uvs[q++] = 1 - r / (rows - 1)
    }
  }
  const indices = new Uint32Array((cols - 1) * (rows - 1) * 6)
  let k = 0
  for (let r = 0; r < rows - 1; r++) {
    for (let c = 0; c < cols - 1; c++) {
      const a = r * cols + c
      const b = a + 1
      const d = a + cols
      const e = d + 1
      indices[k++] = a; indices[k++] = d; indices[k++] = b
      indices[k++] = b; indices[k++] = d; indices[k++] = e
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setAttribute('uv', new THREE.BufferAttribute(uvs, 2))
  geometry.setIndex(new THREE.BufferAttribute(indices, 1))
  geometry.computeVertexNormals()
  const material = new THREE.MeshLambertMaterial({
    map: textures.clcd?.[String(props.year)] || textures.terrain,
    alphaTest: 0.35,
    side: THREE.FrontSide
  })
  terrainMesh = new THREE.Mesh(geometry, material)
  terrainMesh.frustumCulled = false
  terrainGroup.add(terrainMesh)
}

function addBoundaries(boundaries) {
  const heightOffset = 0.055
  const citySegs = []
  const districtSegs = []
  const pushSegs = (target, rings) => {
    for (const ring of rings || []) {
      for (let i = 0; i < ring.length - 1; i++) {
        for (const pt of [ring[i], ring[i + 1]]) {
          const { x, z } = worldPosFromLonLat(pt[0], pt[1])
          target.push(x, heightAtLonLat(pt[0], pt[1]) + heightOffset, z)
        }
      }
    }
  }
  pushSegs(citySegs, boundaries.city && boundaries.city.rings)
  for (const d of boundaries.districts || []) pushSegs(districtSegs, d.rings)

  const makeLine = (segments, color, linewidth, opacity) => {
    if (!segments.length) return null
    const geom = new LineSegmentsGeometry()
    geom.setPositions(segments)
    const mat = new LineMaterial({ color, linewidth, transparent: true, opacity, depthTest: true })
    mat.resolution.set(stage.value.clientWidth, stage.value.clientHeight)
    lineMaterials.push(mat)
    const line = new LineSegments2(geom, mat)
    line.computeLineDistances()
    return line
  }
  const city = makeLine(citySegs, isDark.value ? 0xffe6a3 : 0x1e3a5f, 2.6, 1.0)
  if (city) {
    cityMaterial = city.material
    boundaryGroup.add(city)
  }
  const districts = makeLine(districtSegs, isDark.value ? 0xf6f1dd : 0x4a90d9, 1.0, isDark.value ? 0.55 : 0.7)
  if (districts) {
    districtMaterial = districts.material
    boundaryGroup.add(districts)
  }
}

function addLabels(labels) {
  for (const item of labels || []) {
    const { x, z } = worldPosFromLonLat(item.lon, item.lat)
    const el = document.createElement('div')
    el.className = `terrain-label kind-${item.kind || 'town'}`
    el.textContent = item.name
    const obj = new CSS2DObject(el)
    obj.position.set(x, heightAtLonLat(item.lon, item.lat) + 0.10, z)
    obj.userData = { kind: item.kind }
    const prio = item.kind === 'city' ? 0 : item.kind === 'district' ? 1 : 2
    labelEntries.push({ el, kind: item.kind, priority: prio })
    labelsGroup.add(obj)
  }
}

// 屏幕空间标签去重：按城市→区县→镇优先级保留，减少西部城区标注重叠
function declutterLabels() {
  if (!labelEntries.length || !showLabels.value) return
  const used = []
  const entries = [...labelEntries].sort((a, b) => a.priority - b.priority)
  for (const entry of entries) {
    const el = entry.el
    el.style.visibility = 'visible'
    const r = el.getBoundingClientRect()
    if (!r.width || !r.height) continue
    const pad = 4
    const hit = used.some((u) => !(r.right + pad < u.left || r.left - pad > u.right || r.bottom + pad < u.top || r.top - pad > u.bottom))
    if (hit) el.style.visibility = 'hidden'
    else used.push(r)
  }
}

function addStars() {
  const count = 1600
  const pos = new Float32Array(count * 3)
  for (let i = 0; i < count; i++) {
    const r = 380 + Math.random() * 160
    const theta = Math.random() * Math.PI * 2
    const phi = Math.acos(1 - Math.random() * 1.2)
    pos[i * 3] = r * Math.sin(phi) * Math.cos(theta)
    pos[i * 3 + 1] = r * Math.cos(phi) * 0.7 + 40
    pos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta)
  }
  const geom = new THREE.BufferGeometry()
  geom.setAttribute('position', new THREE.BufferAttribute(pos, 3))
  const mat = new THREE.PointsMaterial({ color: 0xbfd4ff, size: 0.55, transparent: true, opacity: 0.75, depthWrite: false })
  starsGroup.add(new THREE.Points(geom, mat))
}

function emitLegend() {
  if (coverMode.value === 'terrain') {
    emit('legend-change', [{ name: '地形底色（高程+晕渲）', color: '#4E7A55' }])
  } else {
    emit('legend-change', CLASSES.map((c) => ({ name: c.name, color: c.color })))
  }
}

function applyCover() {
  if (!terrainMesh) return
  let next = textures.terrain
  if (coverMode.value === 'clcd') {
    next = textures.clcd?.[String(props.year)] || textures.terrain
  } else if (coverMode.value === 'globe') {
    next = textures.globe?.[String(globeYear.value)] || textures.terrain
  }
  if (next) {
    terrainMesh.material.map = next
    terrainMesh.material.needsUpdate = true
  }
  emitLegend()
}

function applyVisibility() {
  if (labelsGroup) labelsGroup.visible = showLabels.value
  if (boundaryGroup) boundaryGroup.visible = showBoundary.value
  if (starsGroup) starsGroup.visible = showStars.value && isDark.value
}

function applyTheme() {
  if (scene) scene.background = new THREE.Color(isDark.value ? '#04070e' : '#f4f6f9')
  if (cityMaterial) cityMaterial.color.set(isDark.value ? 0xffe6a3 : 0x1e3a5f)
  if (districtMaterial) {
    districtMaterial.color.set(isDark.value ? 0xf6f1dd : 0x4a90d9)
    districtMaterial.opacity = isDark.value ? 0.55 : 0.7
  }
  applyVisibility()
}

function toggleTheme() {
  isDark.value = !isDark.value
  if (isDark.value) showStars.value = true
  applyTheme()
}

function fitCamera() {
  if (!camera || !controls || !meta) return
  const topY = (meta.heightMax - meta.heightMin) * meta.verticalUnit * exag.value
  const radius = Math.max(0.5 * Math.sqrt(meta.worldWidth ** 2 + meta.worldDepth ** 2 + topY ** 2), 1)
  const fov = (camera.fov * Math.PI) / 180
  const dist = (radius / Math.sin(fov / 2)) * 1.08
  const center = new THREE.Vector3(0, topY * 0.25, 0)
  // 从正南向北俯视（略微俯角），保证北在上、东在右：主城区在左下、城口县在上方
  const dir = new THREE.Vector3(0, 0.86, 0.52).normalize()
  camera.position.copy(center).add(dir.multiplyScalar(dist))
  camera.near = Math.max(0.1, dist / 1000)
  camera.far = dist * 20
  camera.updateProjectionMatrix()
  controls.target.copy(center)
  controls.minDistance = dist * 0.32
  controls.maxDistance = dist * 3.2
  controls.maxPolarAngle = Math.PI * 0.49
  controls.update()
  tilt.value = 32
}

function setExag(value) {
  if (exag.value === value) return
  exag.value = value
  if (terrainGroup) terrainGroup.scale.y = value
  fitCamera()
}

function applyTilt() {
  if (!camera || !controls) return
  const offset = camera.position.clone().sub(controls.target)
  const sph = new THREE.Spherical().setFromVector3(offset)
  sph.phi = THREE.MathUtils.degToRad(Math.min(89, Math.max(1, tilt.value)))
  camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(sph))
  controls.update()
}

function setTiltFromCamera() {
  if (!camera || !controls) return
  const offset = camera.position.clone().sub(controls.target)
  const sph = new THREE.Spherical().setFromVector3(offset)
  tilt.value = Math.round(THREE.MathUtils.radToDeg(Math.min(85, Math.max(1, sph.phi))))
}

function setTopView() {
  tilt.value = 1
  applyTilt()
}

function resetView() {
  exag.value = 1
  if (terrainGroup) terrainGroup.scale.y = 1
  coverMode.value = 'clcd'
  applyCover()
  showBoundary.value = true
  showLabels.value = true
  showStars.value = false
  applyTheme()
  fitCamera()
}

function updateCenterReadout() {
  if (!meta || !controls) return
  const p = controls.target
  const { lon, lat } = lonLatFromWorld(p.x, p.z)
  const elev = heightAtLonLat(lon, lat) / meta.verticalUnit + meta.heightMin
  readout.title = `中心高程 ${Math.round(elev)} m`
  readout.sub = `${lat.toFixed(3)}°N · ${lon.toFixed(3)}°E`
}

function pick(ev, force = false) {
  if (!meta || !camera || !terrainMesh) return null
  const now = performance.now()
  if (!force && now - lastPick < 70) return null
  lastPick = now
  const rect = renderer.domElement.getBoundingClientRect()
  const nx = ((ev.clientX - rect.left) / rect.width) * 2 - 1
  const ny = -((ev.clientY - rect.top) / rect.height) * 2 + 1
  raycaster.setFromCamera(new THREE.Vector2(nx, ny), camera)
  const hits = raycaster.intersectObject(terrainMesh, false)
  if (!hits.length) return null
  const hit = hits[0].point
  const { lon, lat } = lonLatFromWorld(hit.x, hit.z)
  const elev = (hit.y / exag.value) / meta.verticalUnit + meta.heightMin
  return { lon, lat, elev }
}

function handlePointerMove(ev) {
  const p = pick(ev)
  if (!p) return
  readout.title = `高程 ${Math.round(p.elev)} m`
  readout.sub = `${p.lat.toFixed(4)}°N · ${p.lon.toFixed(4)}°E`
}

function handlePointerLeave() {
  updateCenterReadout()
}

function haversineKm(a, b) {
  const R = 6371.0088
  const rad = Math.PI / 180
  const dLat = (b.lat - a.lat) * rad
  const dLon = (b.lon - a.lon) * rad
  const la1 = a.lat * rad, la2 = b.lat * rad
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(la1) * Math.cos(la2) * Math.sin(dLon / 2) ** 2
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)))
}

function clearMeasure() {
  if (measureLine) {
    measureLine.parent?.remove(measureLine)
    measureLine.geometry.dispose()
    measureLine.material.dispose()
    measureLine = null
  }
  if (measureLabel) {
    measureLabel.parent?.remove(measureLabel)
    measureLabel.element?.remove()
    measureLabel = null
  }
  measurePoints = []
}

function toggleMeasure() {
  measureMode.value = !measureMode.value
  if (!measureMode.value) {
    clearMeasure()
    readout.title = '中心高程 —'
    updateCenterReadout()
  } else {
    clearMeasure()
    readout.title = '测距模式'
    readout.sub = '依次点击地表两点，计算球面距离'
  }
}

function handleMeasureClick(ev) {
  if (!measureMode.value) return
  const p = pick(ev, true)
  if (!p) return
  // 第三次点击重新开始
  if (measurePoints.length >= 2) clearMeasure()
  measurePoints.push(p)
  if (measurePoints.length < 2) {
    readout.title = '测距：已选起点'
    readout.sub = `${p.lat.toFixed(4)}°N · ${p.lon.toFixed(4)}°E`
    return
  }
  const [a, b] = measurePoints
  const pa = worldPosFromLonLat(a.lon, a.lat)
  const pb = worldPosFromLonLat(b.lon, b.lat)
  const ya = heightAtLonLat(a.lon, a.lat) + 0.16
  const yb = heightAtLonLat(b.lon, b.lat) + 0.16
  const geom = new LineSegmentsGeometry()
  geom.setPositions([pa.x, ya, pa.z, pb.x, yb, pb.z])
  const mat = new LineMaterial({ color: 0xffd166, linewidth: 2.2, transparent: true, opacity: 1 })
  mat.resolution.set(stage.value.clientWidth, stage.value.clientHeight)
  lineMaterials.push(mat)
  measureLine = new LineSegments2(geom, mat)
  measureLine.computeLineDistances()
  measureGroup.add(measureLine)
  const km = haversineKm(a, b)
  const el = document.createElement('div')
  el.className = 'terrain-label'
  el.style.color = '#ffd166'
  el.style.fontWeight = '700'
  el.textContent = `${km.toFixed(2)} km`
  const obj = new CSS2DObject(el)
  obj.position.set((pa.x + pb.x) / 2, (ya + yb) / 2 + 0.1, (pa.z + pb.z) / 2)
  measureLabel = obj
  measureGroup.add(obj)
  readout.title = `测距 ${km.toFixed(2)} km`
  readout.sub = `${a.lat.toFixed(3)}°N,${a.lon.toFixed(3)}°E → ${b.lat.toFixed(3)}°N,${b.lon.toFixed(3)}°E`
}

function capture() {
  if (!renderer) return
  renderer.render(scene, camera)
  const a = document.createElement('a')
  a.href = renderer.domElement.toDataURL('image/png')
  a.download = `重庆3D地形_${props.year}_${exag.value}x_${Date.now()}.png`
  a.click()
}

function toggleFullscreen() {
  if (!root.value) return
  if (!document.fullscreenElement) root.value.requestFullscreen?.()
  else document.exitFullscreen?.()
}

function onFullscreenChange() {
  isFullscreen.value = document.fullscreenElement === root.value
  setTimeout(resize, 80)
}

function resize() {
  if (!renderer || !camera || !stage.value) return
  const w = stage.value.clientWidth || 1
  const h = stage.value.clientHeight || 1
  // 必须同步更新 canvas 的 CSS 尺寸：若只更新 drawing buffer，浏览器缩放/
  // Windows 显示缩放（devicePixelRatio ≠ 1）时 canvas 的可见大小会偏离 stage，
  // 而 CSS2D 标签仍按 stage 尺寸定位，造成不同浏览器下标签整体偏上/偏下。
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.setSize(w, h)
  labelRenderer.setSize(w, h)
  camera.aspect = w / h
  camera.updateProjectionMatrix()
  lineMaterials.forEach((m) => m.resolution.set(w, h))
}

function animate() {
  if (disposed) return
  raf = requestAnimationFrame(animate)
  if (controls) controls.update()
  if (renderer && scene && camera) renderer.render(scene, camera)
  if (labelRenderer && scene && camera) labelRenderer.render(scene, camera)
  const now = performance.now()
  if (showLabels.value && now - lastDeclutter > 220) {
    lastDeclutter = now
    declutterLabels()
  }
}

async function loadData() {
  loading.value = true
  error.value = ''
  try {
    // meta 使用查询串绕过旧缓存：曾出现浏览器缓存旧版 meta（textures 为字符串）导致贴图加载失败
    const cacheBust = `v=${Date.now()}`
    meta = await fetch(`${BASE}/meta.json?${cacheBust}`).then((r) => {
      if (!r.ok) throw new Error(`meta.json ${r.status}`)
      return r.json()
    })
    const [hbuf, lb, bd] = await Promise.all([
      fetch(`${BASE}/height.bin?${cacheBust}`).then((r) => r.arrayBuffer()),
      fetch(`${BASE}/labels.json?${cacheBust}`).then((r) => r.json()),
      fetch(`${BASE}/boundaries.json?${cacheBust}`).then((r) => r.json())
    ])
    heights = new Float32Array(hbuf)
    const loader = new THREE.TextureLoader()
    // 单张贴图失败时重试并降级为空，不让一张可选贴图拖垮整个 3D 场景
    const loadTextureSafe = async (url) => {
      if (!url) return null
      for (let i = 0; i < 2; i++) {
        try {
          const t = await loader.loadAsync(url)
          t.colorSpace = THREE.SRGBColorSpace
          t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy())
          return t
        } catch (e) {
          if (i === 1 || !url) {
            console.warn('贴图加载失败：', url, e && (e.type || e.message) ? (e.message || e.type) : e)
            return null
          }
          await new Promise((r) => setTimeout(r, 250))
        }
      }
      return null
    }
    const clcdYears = meta.clcdYears || [2000, 2005, 2010, 2015, 2020, 2025]
    const globeYears = meta.globeYears || [2000, 2010, 2020]
    const baseUrl = (meta.textures && meta.textures.terrain) || `${BASE}/terrain_base.png`
    const tBase = await loadTextureSafe(baseUrl)
    if (!tBase) throw new Error(`基础贴图加载失败：${baseUrl}`)
    const [clcdList, globeList] = await Promise.all([
      Promise.all(clcdYears.map(async (y) => [y, await loadTextureSafe(meta.textures.clcd[String(y)])])),
      Promise.all(globeYears.map(async (y) => [y, await loadTextureSafe(meta.textures.globe[String(y)])]))
    ])
    textures = {
      terrain: tBase,
      clcd: Object.fromEntries(clcdList.map(([y, t]) => [String(y), t]).filter(([, t]) => t)),
      globe: Object.fromEntries(globeList.map(([y, t]) => [String(y), t]).filter(([, t]) => t))
    }
    buildTerrain()
    addBoundaries(bd)
    addLabels(lb)
    addStars()
    applyCover()
    applyTheme()
    fitCamera()
    updateCenterReadout()
  } catch (e) {
    error.value = '3D 地形加载失败：' + (e && e.message ? e.message : (e && e.type ? e.type : String(e)))
  } finally {
    loading.value = false
  }
}

function init() {
  if (!stage.value) return
  scene = new THREE.Scene()
  scene.background = new THREE.Color(isDark.value ? '#04070e' : '#f4f6f9')
  camera = new THREE.PerspectiveCamera(36, 1, 0.1, 5000)
  renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))
  renderer.outputColorSpace = THREE.SRGBColorSpace
  renderer.domElement.style.display = 'block'
  stage.value.appendChild(renderer.domElement)
  labelRenderer = new CSS2DRenderer()
  labelRenderer.domElement.style.position = 'absolute'
  labelRenderer.domElement.style.inset = '0'
  labelRenderer.domElement.style.pointerEvents = 'none'
  stage.value.appendChild(labelRenderer.domElement)
  labelRenderer.domElement.className = 'terrain-label-layer'

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.screenSpacePanning = true
  controls.autoRotate = false

  scene.add(new THREE.HemisphereLight(0xcad8ff, 0x142319, 1.35))
  const sun = new THREE.DirectionalLight(0xffffff, 2.0)
  sun.position.set(80, 140, 100)
  scene.add(sun)

  terrainGroup = new THREE.Group()
  labelsGroup = new THREE.Group()
  boundaryGroup = new THREE.Group()
  starsGroup = new THREE.Group()
  measureGroup = new THREE.Group()
  terrainGroup.add(labelsGroup)
  terrainGroup.add(boundaryGroup)
  terrainGroup.add(measureGroup)
  terrainGroup.scale.y = exag.value
  scene.add(terrainGroup)
  scene.add(starsGroup)

  raycaster = new THREE.Raycaster()
  pointerMoveHandler = (ev) => handlePointerMove(ev)
  pointerLeaveHandler = () => handlePointerLeave()
  measureClickHandler = (ev) => handleMeasureClick(ev)
  renderer.domElement.addEventListener('pointermove', pointerMoveHandler)
  renderer.domElement.addEventListener('pointerleave', pointerLeaveHandler)
  renderer.domElement.addEventListener('click', measureClickHandler)
  document.addEventListener('fullscreenchange', onFullscreenChange)
  controls.addEventListener('change', updateCenterReadout)
  resizeObserver = new ResizeObserver(resize)
  resizeObserver.observe(stage.value)
  resize()
  animate()
  loadData()
}

onMounted(init)
onBeforeUnmount(() => {
  disposed = true
  if (raf) cancelAnimationFrame(raf)
  if (resizeObserver) resizeObserver.disconnect()
  if (pointerMoveHandler && renderer) renderer.domElement.removeEventListener('pointermove', pointerMoveHandler)
  if (pointerLeaveHandler && renderer) renderer.domElement.removeEventListener('pointerleave', pointerLeaveHandler)
  if (measureClickHandler && renderer) renderer.domElement.removeEventListener('click', measureClickHandler)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  clearMeasure()
  if (controls) controls.dispose()
  if (terrainMesh) {
    terrainMesh.geometry.dispose()
    terrainMesh.material.dispose()
  }
  if (scene) {
    scene.traverse((obj) => {
      if (obj.geometry && obj !== terrainMesh) obj.geometry.dispose?.()
      if (obj.material && obj !== terrainMesh) {
        if (Array.isArray(obj.material)) obj.material.forEach((m) => m.dispose?.())
        else obj.material.dispose?.()
      }
    })
  }
  if (renderer) {
    renderer.dispose()
    renderer.domElement.remove()
  }
  if (labelRenderer) labelRenderer.domElement.remove()
  renderer = null; labelRenderer = null; scene = null; camera = null; controls = null
})

watch(() => props.year, () => {
  applyCover()
  updateCenterReadout()
})
</script>

<style scoped>
.terrain-viewer {
  --bg: #f4f6f9;
  --stage-hi: #ffffff;
  --stage-lo: #eaf0f7;
  --panel-bg: rgba(255, 255, 255, 0.94);
  --panel-border: #c9daeb;
  --text: #1e3a5f;
  --muted: #5b7085;
  --btn-bg: #ffffff;
  --btn-border: #b8cce2;
  --btn-text: #1e3a5f;
  --btn-hover: #e8f1fa;
  --btn-active-bg: #2166ac;
  --btn-active-border: #2166ac;
  --btn-active-text: #ffffff;
  --readout-bg: rgba(255, 255, 255, 0.94);
  --readout-border: #c9daeb;
  --label-city: #1e3a5f;
  --label-district: #2166ac;
  --label-town: #37566f;
  --label-shadow: 0 1px 0 #fff, 0 0 3px #fff;
  --loading-bg: #ffffff;
  --loading-border: #9fc0df;
  --loading-text: #1e3a5f;
  --tip: #6b7f94;
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 520px;
  overflow: hidden;
  background: var(--bg);
  color: var(--text);
  font-family: var(--font-sans, "Microsoft YaHei", sans-serif);
}

.terrain-viewer.is-dark {
  --bg: #04070e;
  --stage-hi: #101b2d;
  --stage-lo: #02040a;
  --panel-bg: rgba(5, 10, 20, 0.78);
  --panel-border: rgba(126, 166, 220, 0.28);
  --text: #eef4ff;
  --muted: #9fb4ce;
  --btn-bg: rgba(24, 42, 68, 0.85);
  --btn-border: rgba(143, 180, 226, 0.35);
  --btn-text: #e8f1ff;
  --btn-hover: rgba(42, 75, 118, 0.95);
  --btn-active-bg: #2c6fa8;
  --btn-active-border: #7ab9ef;
  --btn-active-text: #ffffff;
  --readout-bg: rgba(5, 10, 20, 0.68);
  --readout-border: rgba(126, 166, 220, 0.22);
  --label-city: #ffd66b;
  --label-district: #ffe8ad;
  --label-town: #d5e3f5;
  --label-shadow: 0 1px 3px #000, 0 0 2px #000;
  --loading-bg: rgba(5, 12, 24, 0.86);
  --loading-border: rgba(126, 166, 220, 0.35);
  --loading-text: #dceaff;
  --tip: #8fa6c2;
}

.terrain-viewer.is-fullscreen {
  width: 100vw;
  height: 100vh;
  min-height: 0;
  z-index: 9999;
}

.stage {
  position: absolute;
  inset: 0;
  background: radial-gradient(ellipse at 70% 35%, var(--stage-hi) 0%, var(--stage-lo) 100%);
}

.hud {
  position: absolute;
  z-index: 5;
  pointer-events: none;
}

.hud > * { pointer-events: auto; }

.hud-top {
  left: 14px;
  top: 14px;
  max-width: calc(100% - 400px);
  padding: 9px 12px;
  background: var(--panel-bg);
  border: 1px solid var(--panel-border);
  border-radius: 8px;
  backdrop-filter: blur(6px);
  box-shadow: 0 2px 10px rgba(30, 58, 95, 0.08);
}

.hud-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text);
}

.hud-sub {
  margin-top: 3px;
  font-size: 11px;
  color: var(--muted);
}

.hud-top-right {
  right: 14px;
  top: 14px;
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 6px;
  max-width: 430px;
}

.hud-bottom {
  left: 14px;
  right: 14px;
  bottom: 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 9px 11px;
  background: var(--panel-bg);
  border: 1px solid var(--panel-border);
  border-radius: 8px;
  backdrop-filter: blur(6px);
  box-shadow: 0 2px 10px rgba(30, 58, 95, 0.08);
}

.hud-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.hud-btn,
.hud-select {
  height: 28px;
  padding: 0 10px;
  border: 1px solid var(--btn-border);
  border-radius: 5px;
  background: var(--btn-bg);
  color: var(--btn-text);
  font-size: 12px;
  cursor: pointer;
}

.hud-btn:hover { background: var(--btn-hover); }
.hud-btn.active {
  background: var(--btn-active-bg);
  border-color: var(--btn-active-border);
  color: var(--btn-active-text);
}

.hud-slider {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12px;
  color: var(--muted);
}

.hud-slider input { width: 90px; accent-color: #2166ac; }
.hud-slider span { width: 30px; color: var(--muted); }

.hud-check {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
  cursor: pointer;
}

.hud-check.disabled { opacity: 0.45; cursor: default; }
.hud-check input { accent-color: #2166ac; }

.hud-tip {
  margin-left: auto;
  font-size: 11px;
  color: var(--tip);
  white-space: nowrap;
}

.hud-tip.inline {
  margin-left: 0;
  white-space: normal;
}

.readout {
  position: absolute;
  right: 14px;
  bottom: 96px;
  z-index: 5;
  padding: 7px 10px;
  background: var(--readout-bg);
  border: 1px solid var(--readout-border);
  border-radius: 6px;
  pointer-events: none;
  box-shadow: 0 2px 8px rgba(30, 58, 95, 0.08);
}

.readout-main { font-size: 13px; color: var(--text); }
.readout-sub { margin-top: 2px; font-size: 11px; color: var(--muted); }

.terrain-label-layer {
  position: absolute;
  inset: 0;
}

:deep(.terrain-label) {
  color: var(--label-town);
  font-size: 10px;
  line-height: 1;
  white-space: nowrap;
  text-shadow: var(--label-shadow);
  font-weight: 500;
}

:deep(.terrain-label.kind-city) {
  color: var(--label-city);
  font-size: 14px;
  font-weight: 700;
}

:deep(.terrain-label.kind-district) {
  color: var(--label-district);
  font-size: 12px;
  font-weight: 600;
}

:deep(.terrain-label.kind-town) {
  color: var(--label-town);
  font-size: 10px;
}

.viewer-loading,
.viewer-error {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  z-index: 10;
  padding: 9px 14px;
  border-radius: 6px;
  font-size: 13px;
}

.viewer-loading {
  background: var(--loading-bg);
  border: 1px solid var(--loading-border);
  color: var(--loading-text);
}

.viewer-error {
  background: #fff;
  border: 1px solid #d73027;
  color: #b3261e;
}

@media (max-width: 900px) {
  .hud-top-right { top: 78px; max-width: 300px; }
  .hud-tip { display: none; }
}
</style>
