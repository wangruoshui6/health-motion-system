<template>
  <div class="track-page" v-loading="loading">
    <div class="header-row">
      <div>
        <h2 class="page-title">户外运动轨迹与生理负荷建模</h2>
        <p class="page-subtitle">
          GPX 协议解析 + 道格拉斯-普克抽稀 + Karvonen 心率五区间 + Banister (TRIMP / ATL / CTL / TSB) 负荷模型
        </p>
      </div>
      <div class="btn-group">
        <el-upload
          :auto-upload="false"
          :show-file-list="false"
          accept=".gpx"
          :on-change="uploadGpx"
        >
          <el-button>导入手表/Keep GPX 文件</el-button>
        </el-upload>
        <el-button type="primary" @click="importSample">一键导入 5.2km GPX 样例</el-button>
      </div>
    </div>

    <!-- 轨迹概览 KPI -->
    <div class="kpi-strip" v-if="activeTrack">
      <div class="panel-card mini-stat">
        <span class="s-lbl">总距离</span>
        <strong class="kpi-num">{{ activeTrack.distance_km }} <small>km</small></strong>
      </div>
      <div class="panel-card mini-stat">
        <span class="s-lbl">平均配速</span>
        <strong class="kpi-num">{{ formatPace(activeTrack.avg_pace_min_km) }} <small>/km</small></strong>
      </div>
      <div class="panel-card mini-stat">
        <span class="s-lbl">平均 / 最大心率</span>
        <strong class="kpi-num">{{ activeTrack.avg_hr }} / {{ activeTrack.max_hr }} <small>bpm</small></strong>
      </div>
      <div class="panel-card mini-stat">
        <span class="s-lbl">Banister TRIMP 冲量</span>
        <strong class="kpi-num c-blue">{{ activeTrack.trimp_score }}</strong>
      </div>
      <div class="panel-card mini-stat">
        <span class="s-lbl">有氧解耦率 / 效率因子</span>
        <strong class="kpi-num" :class="(activeTrack.aerobic_metrics?.decoupling_pct || 0) > 10 ? 'c-warn' : 'c-green'">
          {{ activeTrack.aerobic_metrics?.decoupling_pct ?? 0 }}%
          <small>EF {{ activeTrack.aerobic_metrics?.ef_overall ?? 0 }}</small>
        </strong>
      </div>
    </div>

    <!-- 地图 + Karvonen 心率区间 -->
    <div class="track-grid" v-if="activeTrack">
      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">{{ activeTrack.title }}（按心率强度分段着色）</span>
          <div class="hr-legend">
            <span class="lg-dot" style="background: #38bdf8"></span>Z2燃脂
            <span class="lg-dot" style="background: #10b981"></span>Z3有氧
            <span class="lg-dot" style="background: #f59e0b"></span>Z4阈值
            <span class="lg-dot" style="background: #ef4444"></span>Z5极限
          </div>
        </div>
        <div ref="mapContainerRef" class="map-box"></div>
        <div class="replay-bar" v-if="activeTrack.points?.length">
          <el-button size="small" type="primary" @click="toggleReplay">
            {{ isReplaying ? '暂停回放' : '动态回放轨迹' }}
          </el-button>
          <el-slider
            v-model="replayIdx"
            :min="0"
            :max="activeTrack.points.length - 1"
            :show-tooltip="false"
            style="flex: 1"
            @input="moveReplayMarker"
          />
          <span class="replay-info kpi-num">
            {{ activeTrack.points[replayIdx]?.distance_acc_km }}km · {{ activeTrack.points[replayIdx]?.heart_rate }}bpm
          </span>
        </div>
      </div>

      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">Karvonen 储备心率五区间分布</span>
          <el-tag size="small">静息 {{ activeTrack.hr_zones?.resting_hr }} / 最大 {{ activeTrack.hr_zones?.max_hr }}</el-tag>
        </div>
        <div ref="zoneChartRef" class="zone-chart"></div>
      </div>
    </div>

    <!-- 新增：配速 / 心率 / 海拔三轴联动曲线 -->
    <div class="panel-card" style="margin-bottom: 18px" v-if="activeTrack?.points?.length">
      <div class="card-head">
        <span class="card-title">配速 / 心率 / 海拔三轴同步分析曲线</span>
        <el-tag size="small" type="info">{{ activeTrack.aerobic_metrics?.status }}</el-tag>
      </div>
      <div ref="profileChartRef" class="profile-chart"></div>
    </div>

    <!-- Banister ATL / CTL / TSB 28天体能负荷模型 -->
    <div class="panel-card load-card">
      <div class="card-head">
        <span class="card-title">Banister 脉冲-响应体能负荷模型（7日急性疲劳 ATL / 42日慢性体能 CTL / TSB 状态平衡）</span>
        <el-tag type="warning" size="small">TSB &lt; -15 提示过度训练风险</el-tag>
      </div>
      <div ref="loadChartRef" class="load-chart"></div>
    </div>

    <!-- 历史轨迹列表 -->
    <div class="panel-card" style="margin-top: 18px" v-if="tracks.length">
      <div class="card-head">
        <span class="card-title">已导入户外运动轨迹记录</span>
      </div>
      <el-table :data="tracks" size="small" stripe>
        <el-table-column prop="title" label="训练名称" />
        <el-table-column prop="distance_km" label="距离(km)" width="100" />
        <el-table-column label="平均配速" width="110">
          <template #default="{ row }">{{ formatPace(row.avg_pace_min_km) }}/km</template>
        </el-table-column>
        <el-table-column prop="avg_hr" label="平均心率" width="100" />
        <el-table-column prop="trimp_score" label="TRIMP冲量" width="110" />
        <el-table-column label="抽稀压缩" width="130">
          <template #default="{ row }">{{ row.raw_point_count }}→{{ row.simplified_point_count }} (-{{ row.compression_pct }}%)</template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button link type="primary" @click="selectTrack(row.id)">查看轨迹</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import L from 'leaflet'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const loading = ref(false)
const tracks = ref<any[]>([])
const activeTrack = ref<any>(null)
const loadSeries = ref<any[]>([])

const mapContainerRef = ref<HTMLElement>()
const zoneChartRef = ref<HTMLElement>()
const loadChartRef = ref<HTMLElement>()
const profileChartRef = ref<HTMLElement>()

const replayIdx = ref(0)
const isReplaying = ref(false)
let replayTimer: number | null = null
let replayMarker: L.CircleMarker | null = null

let mapInstance: L.Map | null = null
let zoneChart: echarts.ECharts | null = null
let loadChart: echarts.ECharts | null = null
let profileChart: echarts.ECharts | null = null

const formatPace = (pace: number) => {
  if (!pace) return '--'
  const mins = Math.floor(pace)
  const secs = Math.round((pace - mins) * 60)
  return `${mins}'${String(secs).padStart(2, '0')}"`
}

const hrToColor = (hr: number, rhr: number, maxHr: number) => {
  const pct = (hr - rhr) / Math.max(maxHr - rhr, 40)
  if (pct < 0.6) return '#94a3b8'
  if (pct < 0.7) return '#38bdf8'
  if (pct < 0.8) return '#10b981'
  if (pct < 0.9) return '#f59e0b'
  return '#ef4444'
}

const renderMap = () => {
  if (!mapContainerRef.value || !activeTrack.value?.points?.length) return
  if (mapInstance) {
    mapInstance.remove()
    mapInstance = null
  }
  const pts = activeTrack.value.points
  const rhr = activeTrack.value.hr_zones?.resting_hr || 60
  const maxHr = activeTrack.value.hr_zones?.max_hr || 195

  mapInstance = L.map(mapContainerRef.value, { zoomControl: true })
  L.tileLayer(
    'https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}',
    {
      subdomains: ['1', '2', '3', '4'],
      attribution: '&copy; 高德地图底图',
      maxZoom: 18
    }
  ).addTo(mapInstance)

  const bounds: [number, number][] = []
  for (let i = 1; i < pts.length; i++) {
    const p1 = pts[i - 1]
    const p2 = pts[i]
    bounds.push([p1.lat, p1.lng])
    L.polyline(
      [
        [p1.lat, p1.lng],
        [p2.lat, p2.lng]
      ],
      {
        color: hrToColor(p2.heart_rate, rhr, maxHr),
        weight: 5,
        opacity: 0.92
      }
    ).addTo(mapInstance)
  }
  const last = pts[pts.length - 1]
  bounds.push([last.lat, last.lng])

  L.circleMarker([pts[0].lat, pts[0].lng], {
    radius: 7,
    color: '#ffffff',
    weight: 2,
    fillColor: '#10b981',
    fillOpacity: 1
  })
    .bindPopup('起点')
    .addTo(mapInstance)

  L.circleMarker([last.lat, last.lng], {
    radius: 7,
    color: '#ffffff',
    weight: 2,
    fillColor: '#ef4444',
    fillOpacity: 1
  })
    .bindPopup(`终点 (${activeTrack.value.distance_km} km)`)
    .addTo(mapInstance)

  mapInstance.fitBounds(bounds, { padding: [26, 26] })

  replayIdx.value = 0
  replayMarker = L.circleMarker([pts[0].lat, pts[0].lng], {
    radius: 8,
    color: '#0f172a',
    weight: 2.5,
    fillColor: '#facc15',
    fillOpacity: 1
  }).addTo(mapInstance)
}

const moveReplayMarker = () => {
  if (!replayMarker || !activeTrack.value?.points?.length) return
  const pt = activeTrack.value.points[replayIdx.value]
  if (pt) {
    replayMarker.setLatLng([pt.lat, pt.lng])
  }
}

const toggleReplay = () => {
  if (isReplaying.value) {
    isReplaying.value = false
    if (replayTimer) {
      clearInterval(replayTimer)
      replayTimer = null
    }
    return
  }
  const maxIdx = (activeTrack.value?.points?.length || 1) - 1
  if (replayIdx.value >= maxIdx) replayIdx.value = 0
  isReplaying.value = true
  replayTimer = window.setInterval(() => {
    if (replayIdx.value >= maxIdx) {
      toggleReplay()
      return
    }
    replayIdx.value += 1
    moveReplayMarker()
  }, 160)
}

const renderProfileChart = () => {
  if (!profileChartRef.value || !activeTrack.value?.points?.length) return
  const pts = activeTrack.value.points
  profileChart?.dispose()
  profileChart = echarts.init(profileChartRef.value)
  profileChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { bottom: 0 },
    grid: { left: 48, right: 54, top: 34, bottom: 42 },
    xAxis: { type: 'category', data: pts.map((p: any) => `${p.distance_acc_km}km`) },
    yAxis: [
      { type: 'value', name: '心率(bpm)', min: 100, max: 195 },
      { type: 'value', name: '海拔(m)', position: 'right' }
    ],
    series: [
      {
        name: '心率',
        type: 'line',
        smooth: true,
        symbol: 'none',
        lineStyle: { width: 2.5, color: '#ef4444' },
        data: pts.map((p: any) => p.heart_rate)
      },
      {
        name: '海拔',
        type: 'line',
        yAxisIndex: 1,
        smooth: true,
        symbol: 'none',
        areaStyle: { color: 'rgba(14, 165, 233, 0.14)' },
        lineStyle: { width: 1.8, color: '#0ea5e9' },
        data: pts.map((p: any) => p.elevation)
      }
    ]
  })
}

const renderZoneChart = () => {
  if (!zoneChartRef.value || !activeTrack.value?.hr_zones?.zones) return
  const zones = activeTrack.value.hr_zones.zones
  zoneChart?.dispose()
  zoneChart = echarts.init(zoneChartRef.value)
  zoneChart.setOption({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 115, right: 34, top: 14, bottom: 20 },
    xAxis: { type: 'value', max: 100, axisLabel: { formatter: '{value}%' } },
    yAxis: {
      type: 'category',
      inverse: true,
      data: zones.map((z: any) => `${z.code} ${z.label.slice(0, 4)}`)
    },
    series: [
      {
        type: 'bar',
        barMaxWidth: 22,
        data: zones.map((z: any) => ({
          value: z.percent,
          itemStyle: { color: z.color, borderRadius: [0, 6, 6, 0] }
        })),
        label: { show: true, position: 'right', formatter: '{c}%' }
      }
    ]
  })
}

const renderLoadChart = () => {
  if (!loadChartRef.value || !loadSeries.value.length) return
  const rows = loadSeries.value
  loadChart?.dispose()
  loadChart = echarts.init(loadChartRef.value)
  loadChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { bottom: 0 },
    grid: { left: 48, right: 48, top: 34, bottom: 42 },
    xAxis: { type: 'category', data: rows.map((r: any) => r.load_date.slice(5)) },
    yAxis: [
      { type: 'value', name: '负荷指数' },
      { type: 'value', name: 'TRIMP' }
    ],
    series: [
      {
        name: '当日 TRIMP',
        type: 'bar',
        yAxisIndex: 1,
        barMaxWidth: 12,
        itemStyle: { color: 'rgba(148, 163, 184, 0.35)', borderRadius: [3, 3, 0, 0] },
        data: rows.map((r: any) => r.daily_trimp)
      },
      {
        name: 'CTL 慢性体能(42天)',
        type: 'line',
        smooth: true,
        lineStyle: { width: 2.5, color: '#0ea5e9' },
        itemStyle: { color: '#0ea5e9' },
        data: rows.map((r: any) => r.ctl_42d)
      },
      {
        name: 'ATL 急性疲劳(7天)',
        type: 'line',
        smooth: true,
        lineStyle: { width: 2.5, color: '#f59e0b' },
        itemStyle: { color: '#f59e0b' },
        data: rows.map((r: any) => r.atl_7d)
      },
      {
        name: 'TSB 状态平衡(CTL-ATL)',
        type: 'line',
        smooth: true,
        lineStyle: { width: 2.5, color: '#10b981' },
        itemStyle: { color: '#10b981' },
        areaStyle: { color: 'rgba(16, 185, 129, 0.10)' },
        data: rows.map((r: any) => r.tsb_balance)
      }
    ]
  })
}

const selectTrack = async (id: number) => {
  loading.value = true
  try {
    activeTrack.value = await api.getTrackDetail(id)
    await nextTick()
    renderMap()
    renderZoneChart()
    renderProfileChart()
  } finally {
    loading.value = false
  }
}

const loadAll = async () => {
  loading.value = true
  try {
    tracks.value = (await api.listTracks()) as any
    loadSeries.value = (await api.getTrainingLoad()) as any
    if (tracks.value.length > 0) {
      activeTrack.value = await api.getTrackDetail(tracks.value[0].id)
    }
    await nextTick()
    renderMap()
    renderZoneChart()
    renderProfileChart()
    renderLoadChart()
  } finally {
    loading.value = false
  }
}

const importSample = async () => {
  loading.value = true
  try {
    activeTrack.value = await api.importSampleTrack()
    tracks.value = (await api.listTracks()) as any
    loadSeries.value = (await api.getTrainingLoad()) as any
    ElMessage.success('已成功导入 5.2km GPX 样例并更新 TRIMP/ATL/CTL 曲线')
    await nextTick()
    renderMap()
    renderZoneChart()
    renderProfileChart()
    renderLoadChart()
  } finally {
    loading.value = false
  }
}

const uploadGpx = async (uploadFile: any) => {
  if (!uploadFile.raw) return
  loading.value = true
  try {
    const fd = new FormData()
    fd.append('file', uploadFile.raw)
    activeTrack.value = await api.importGpx(fd)
    tracks.value = (await api.listTracks()) as any
    loadSeries.value = (await api.getTrainingLoad()) as any
    ElMessage.success('GPX 文件解析完成！')
    await nextTick()
    renderMap()
    renderZoneChart()
    renderProfileChart()
    renderLoadChart()
  } finally {
    loading.value = false
  }
}

const handleResize = () => {
  zoneChart?.resize()
  loadChart?.resize()
  profileChart?.resize()
}

onMounted(() => {
  loadAll()
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  if (replayTimer) clearInterval(replayTimer)
  window.removeEventListener('resize', handleResize)
  mapInstance?.remove()
  zoneChart?.dispose()
  loadChart?.dispose()
  profileChart?.dispose()
})
</script>

<style scoped>
.header-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 18px;
  gap: 12px;
  flex-wrap: wrap;
}

.btn-group {
  display: flex;
  gap: 10px;
}

.kpi-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}

.mini-stat {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.s-lbl {
  font-size: 12px;
  color: #64748b;
}

.mini-stat strong {
  font-size: 20px;
  color: #0f172a;
}

.c-blue {
  color: #0ea5e9;
}
.c-green {
  color: #10b981;
}

.track-grid {
  display: grid;
  grid-template-columns: 1.35fr 1fr;
  gap: 18px;
  margin-bottom: 18px;
}

.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  flex-wrap: wrap;
  gap: 8px;
}

.card-title {
  font-size: 15px;
  font-weight: 700;
}

.hr-legend {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #475569;
}

.lg-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  display: inline-block;
}

.map-box {
  height: 320px;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
}

.zone-chart {
  height: 320px;
}

.load-chart {
  height: 285px;
}

.profile-chart {
  height: 220px;
}

.replay-bar {
  margin-top: 10px;
  display: flex;
  align-items: center;
  gap: 12px;
}

.replay-info {
  font-size: 12px;
  color: #0369a1;
  min-width: 118px;
  text-align: right;
}

.c-warn {
  color: #f59e0b;
}

@media (max-width: 1100px) {
  .kpi-strip {
    grid-template-columns: repeat(2, 1fr);
  }
  .track-grid {
    grid-template-columns: 1fr;
  }
}
</style>
