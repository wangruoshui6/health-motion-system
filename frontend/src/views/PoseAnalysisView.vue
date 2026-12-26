<template>
  <div class="pose-page">
    <div class="header-row">
      <div>
        <h2 class="page-title">智能视觉运动姿态分析引擎</h2>
        <p class="page-subtitle">
          YOLOv8n-Pose (CUDA) → RandomForest 动作自动分类 → One-Euro 防抖 → FSM 计数/静态计时 → DTW 评分 → 幽灵参考线与错姿抓拍
        </p>
      </div>
      <div class="header-right no-print">
        <el-radio-group v-model="activeMode" size="default">
          <el-radio-button value="demo">一键仿真示例</el-radio-button>
          <el-radio-button value="upload">上传真实视频</el-radio-button>
          <el-radio-button value="webcam">实时摄像头检测</el-radio-button>
        </el-radio-group>
        <el-button v-if="currentSession" plain @click="exportPdf">导出 PDF 报告</el-button>
      </div>
    </div>

    <!-- 模式一：一键运行 5 大动作仿真示例 -->
    <div v-if="activeMode === 'demo'" class="panel-card action-panel no-print">
      <div class="panel-desc">
        覆盖<strong>下肢/上肢/手臂/全身有氧/静态核心</strong> 5 类运动场景（均含标准 + 刻意错姿并注入高频抖动噪声），点击即可完整体验分析流水线：
      </div>
      <div class="demo-cards">
        <div
          v-for="item in exerciseOptions"
          :key="item.value"
          class="demo-card"
          :class="{ selected: selectedExercise === item.value }"
          @click="selectedExercise = item.value"
        >
          <div class="demo-card-top">
            <span class="demo-name">{{ item.label }}</span>
            <el-tag size="small" effect="plain">{{ item.tag }}</el-tag>
          </div>
          <div class="demo-metrics">{{ item.desc }}</div>
          <el-button
            type="primary"
            size="small"
            :loading="analyzing && selectedExercise === item.value"
            @click.stop="runDemo(item.value)"
            style="margin-top: 10px; width: 100%"
          >
            生成并分析
          </el-button>
        </div>
      </div>
    </div>

    <!-- 模式二：上传真实视频（含 auto 智能自动识别） -->
    <div v-if="activeMode === 'upload'" class="panel-card action-panel no-print">
      <div class="upload-bar">
        <el-select v-model="selectedExercise" style="width: 210px">
          <el-option label="✨ 智能自动识别动作类型" value="auto" />
          <el-option
            v-for="item in exerciseOptions"
            :key="item.value"
            :label="`${item.label}（${item.tag}）`"
            :value="item.value"
          />
        </el-select>
        <el-upload
          :auto-upload="false"
          :show-file-list="true"
          :limit="1"
          accept="video/mp4,video/quicktime,video/webm,.mp4,.mov,.avi"
          :on-change="handleFilePick"
        >
          <el-button>选择本地运动视频（5~18 秒 MP4）</el-button>
        </el-upload>
        <el-button type="primary" :loading="analyzing" :disabled="!pickedFile" @click="submitUpload">
          开始神经姿态分析
        </el-button>
      </div>
      <div class="hint-line">
        选择「智能自动识别」后，后端会先提取 12 维运动学统计特征，使用 RandomForest 分类器自动判定动作并路由到对应状态机评估。
      </div>
    </div>

    <!-- 模式三：实时摄像头检测（支持中文语音纠错播报） -->
    <div v-if="activeMode === 'webcam'" class="panel-card action-panel no-print">
      <div class="webcam-toolbar">
        <el-select v-model="selectedExercise" style="width: 170px" @change="resetWebcamAnalyzer">
          <el-option
            v-for="item in exerciseOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <el-button v-if="!webcamRunning" type="primary" @click="startWebcam">开启摄像头实时分析</el-button>
        <el-button v-else type="danger" @click="stopWebcam">停止摄像头</el-button>
        <el-button v-if="webcamRunning" @click="resetWebcamAnalyzer">重置计数</el-button>
        <el-switch v-model="voiceEnabled" active-text="语音纠错播报" inactive-text="静音" />
        <span class="webcam-status">{{ webcamHint }}</span>
      </div>

      <div class="webcam-stage">
        <div class="cam-box">
          <video ref="webcamVideoRef" autoplay playsinline muted class="cam-video"></video>
          <canvas ref="webcamCanvasRef" class="cam-canvas"></canvas>
        </div>
        <div class="cam-metrics">
          <div class="mini-kpi">
            <span>动作计数 / 有效</span>
            <strong class="kpi-num">{{ liveStats.rep_count }} / {{ liveStats.valid_reps }}</strong>
          </div>
          <div class="mini-kpi">
            <span>主关节角</span>
            <strong class="kpi-num">{{ liveStats.primary_angle }}°</strong>
          </div>
          <div class="mini-kpi">
            <span>辅助姿态指标</span>
            <strong class="kpi-num">{{ liveStats.secondary_angle }}</strong>
          </div>
          <div class="mini-kpi">
            <span>状态机阶段</span>
            <strong>{{ liveStats.phase }}</strong>
          </div>
          <div class="mini-kpi">
            <span>实时评分</span>
            <strong class="kpi-num">{{ liveStats.dtw_score }} 分</strong>
          </div>
        </div>
      </div>
    </div>

    <!-- 核心分析结果展示台 -->
    <div v-if="currentSession" class="result-section" v-loading="analyzing">
      <div class="result-banner panel-card">
        <div class="banner-summary">
          <el-tag type="primary" effect="dark">{{ currentSession.exercise_label }}</el-tag>
          <el-tag v-if="currentSession.auto_classified" type="success" effect="plain">
            RandomForest 自动识别
          </el-tag>
          <span class="summary-text">{{ currentSession.summary_text }}</span>
        </div>

        <div v-if="currentSession.auto_probabilities && Object.keys(currentSession.auto_probabilities).length" class="prob-strip">
          <span class="prob-title">自动分类概率分布：</span>
          <el-tag
            v-for="(pct, cls) in currentSession.auto_probabilities"
            :key="cls"
            size="small"
            :type="cls === currentSession.exercise_type ? 'success' : 'info'"
          >
            {{ labelMap[String(cls)] || cls }} {{ pct }}%
          </el-tag>
        </div>

        <div class="banner-metrics">
          <div class="metric-pill">
            <span class="m-label">{{ currentSession.exercise_type === 'plank' ? '核心稳定性评分' : 'DTW 标准度评分' }}</span>
            <span class="m-val kpi-num" :class="currentSession.dtw_score >= 80 ? 'c-green' : 'c-warn'">
              {{ currentSession.dtw_score }} <small>分</small>
            </span>
          </div>
          <div class="metric-pill">
            <span class="m-label">{{ currentSession.exercise_type === 'plank' ? '有效分段 / 总分段' : '有效 / 总尝试' }}</span>
            <span class="m-val kpi-num">
              <span class="c-green">{{ currentSession.valid_reps }}</span> / {{ currentSession.total_reps }}
            </span>
          </div>
          <div class="metric-pill">
            <span class="m-label">One-Euro 去抖降幅</span>
            <span class="m-val kpi-num c-blue">-{{ currentSession.jitter_reduction_pct }}%</span>
          </div>
          <div class="metric-pill">
            <span class="m-label">估算热量消耗</span>
            <span class="m-val kpi-num">{{ currentSession.calories_burned }} <small>kcal</small></span>
          </div>
        </div>
      </div>

      <div class="split-grid">
        <div class="panel-card video-panel">
          <div class="card-head">
            <span class="card-title">骨骼叠加 + 幽灵参考线标注回放 (H.264)</span>
            <div class="speed-btns no-print">
              <el-button size="small" :type="playbackRate === 0.5 ? 'primary' : 'default'" @click="setSpeed(0.5)">
                0.5x 慢放
              </el-button>
              <el-button size="small" :type="playbackRate === 1 ? 'primary' : 'default'" @click="setSpeed(1)">
                1.0x 原速
              </el-button>
            </div>
          </div>
          <div class="video-shell">
            <video
              ref="resultVideoRef"
              :key="currentSession.rendered_video_url"
              :src="currentSession.rendered_video_url"
              controls
              playsinline
              class="result-video"
            ></video>
          </div>
          <div class="video-meta">
            <span>检测引擎：{{ currentSession.detector_backend }}</span>
            <span>时长：{{ currentSession.duration_sec }}s · {{ currentSession.fps }} FPS</span>
          </div>
        </div>

        <div class="right-charts">
          <div class="panel-card">
            <div class="card-head">
              <span class="card-title">关节角度时序曲线（原始抖动 vs One-Euro 滤波）</span>
              <el-tag size="small" type="success">实验一数据可视化</el-tag>
            </div>
            <div ref="angleChartRef" class="angle-chart"></div>
          </div>

          <div class="panel-card">
            <div class="card-head">
              <span class="card-title">
                {{ currentSession.exercise_type === 'plank' ? '各 2.5s 分段稳定性得分' : '逐次动作 DTW 标准度评分（体能衰减监测）' }}
              </span>
            </div>
            <div ref="repChartRef" class="rep-chart"></div>
          </div>
        </div>
      </div>

      <div class="panel-card error-gallery-card">
        <div class="card-head">
          <span class="card-title">高危/不规范动作关键帧抓拍（共检出 {{ currentSession.errors.length }} 处）</span>
          <span class="sub-tip">点击“定位视频帧”可让上方标注视频精准跳转到出错瞬间</span>
        </div>

        <el-empty
          v-if="!currentSession.errors.length"
          description="本次训练全程未检测到错误姿态，动作非常标准！"
          :image-size="60"
        />

        <div v-else class="error-cards">
          <div v-for="err in currentSession.errors" :key="err.id" class="err-card">
            <div class="err-img-wrap">
              <img :src="err.snapshot_url" :alt="err.error_name" class="err-img" />
              <span class="err-time-badge">第 {{ err.rep_index }} 段/次 · {{ err.timestamp_sec }}s</span>
            </div>
            <div class="err-body">
              <div class="err-title-row">
                <el-tag :type="err.severity === 'high' ? 'danger' : 'warning'" size="small" effect="dark">
                  {{ err.severity === 'high' ? '高危代偿' : '幅度不足' }}
                </el-tag>
                <span class="err-name">{{ err.error_name }}</span>
              </div>
              <div class="err-measure">
                实测值：<strong>{{ err.measured_value }}{{ err.unit }}</strong> ｜ 标准阈值：{{ err.threshold_value }}{{ err.unit }}
              </div>
              <div class="err-suggestion">{{ err.suggestion }}</div>
              <el-button
                size="small"
                type="primary"
                plain
                style="margin-top: 8px"
                @click="seekToError(err.timestamp_sec)"
              >
                定位视频第 {{ err.timestamp_sec }}s 处复盘
              </el-button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 历史评测记录 -->
    <div class="panel-card history-card no-print" v-if="historyList.length">
      <div class="card-head">
        <span class="card-title">历史视觉姿态评测记录</span>
      </div>
      <div class="table-scroll">
        <el-table :data="historyList" size="small" stripe>
          <el-table-column prop="id" label="ID" width="58" />
          <el-table-column prop="exercise_label" label="动作类型" width="120" />
          <el-table-column label="来源" width="96">
            <template #default="{ row }">
              <el-tag size="small" type="info">{{ row.source_mode === 'demo_sim' ? '仿真示例' : '上传视频' }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="有效/总数" width="96">
            <template #default="{ row }">{{ row.valid_reps }} / {{ row.total_reps }}</template>
          </el-table-column>
          <el-table-column prop="dtw_score" label="评分" width="84">
            <template #default="{ row }"><strong>{{ row.dtw_score }}</strong> 分</template>
          </el-table-column>
          <el-table-column prop="jitter_reduction_pct" label="滤波降噪" width="92">
            <template #default="{ row }">-{{ row.jitter_reduction_pct }}%</template>
          </el-table-column>
          <el-table-column prop="summary_text" label="诊断结论" min-width="180" show-overflow-tooltip />
          <el-table-column label="操作" width="130">
            <template #default="{ row }">
              <el-button link type="primary" @click="loadSession(row.id)">查看</el-button>
              <el-button link type="danger" @click="removeSession(row.id)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const activeMode = ref<'demo' | 'upload' | 'webcam'>('demo')
const selectedExercise = ref('squat')
const analyzing = ref(false)
const pickedFile = ref<File | null>(null)
const currentSession = ref<any>(null)
const historyList = ref<any[]>([])
const playbackRate = ref(1)
const voiceEnabled = ref(true)

const resultVideoRef = ref<HTMLVideoElement>()
const angleChartRef = ref<HTMLElement>()
const repChartRef = ref<HTMLElement>()
let angleChart: echarts.ECharts | null = null
let repChart: echarts.ECharts | null = null

// 实时摄像头相关
const webcamRunning = ref(false)
const webcamHint = ref('就绪：点击开启摄像头，支持中文语音实时纠错')
const webcamVideoRef = ref<HTMLVideoElement>()
const webcamCanvasRef = ref<HTMLCanvasElement>()
const liveStats = ref({
  rep_count: 0,
  valid_reps: 0,
  primary_angle: 0,
  secondary_angle: 0,
  phase: 'READY',
  dtw_score: 0
})
let mediaStream: MediaStream | null = null
let wsConn: WebSocket | null = null
let sendTimer: number | null = null
let waitingWsReply = false
let lastSpokenRep = 0
let lastSpokenErrAt = 0

const labelMap: Record<string, string> = {
  squat: '标准深蹲',
  pushup: '标准俯卧撑',
  curl: '哑铃弯举',
  jumping_jack: '标准开合跳',
  plank: '平板支撑'
}

const exerciseOptions = [
  { value: 'squat', label: '标准深蹲', tag: '下肢·侧拍', desc: '监测膝角与躯干倾角，抓拍半蹲与弯腰代偿。' },
  { value: 'pushup', label: '标准俯卧撑', tag: '上肢·侧拍', desc: '监测肘角与身体直线角，抓拍塌腰与半程。' },
  { value: 'curl', label: '哑铃弯举', tag: '手臂·侧拍', desc: '监测肘角收缩与肘部偏移比，抓拍甩臂借力。' },
  { value: 'jumping_jack', label: '标准开合跳', tag: '有氧·正拍', desc: '监测双臂展开、双脚开距比及左右手臂对称性。' },
  { value: 'plank', label: '标准平板支撑', tag: '静态·计时', desc: '有效保持秒数计时，塌腰/撅臀立即暂停并告警。' }
]

const SKELETON_EDGES: [string, string][] = [
  ['left_shoulder', 'right_shoulder'],
  ['left_shoulder', 'left_elbow'],
  ['left_elbow', 'left_wrist'],
  ['right_shoulder', 'right_elbow'],
  ['right_elbow', 'right_wrist'],
  ['left_shoulder', 'left_hip'],
  ['right_shoulder', 'right_hip'],
  ['left_hip', 'right_hip'],
  ['left_hip', 'left_knee'],
  ['left_knee', 'left_ankle'],
  ['right_hip', 'right_knee'],
  ['right_knee', 'right_ankle']
]

const speak = (text: string) => {
  if (!voiceEnabled.value || typeof window === 'undefined' || !('speechSynthesis' in window)) return
  window.speechSynthesis.cancel()
  const utter = new SpeechSynthesisUtterance(text)
  utter.lang = 'zh-CN'
  utter.rate = 1.15
  window.speechSynthesis.speak(utter)
}

const exportPdf = () => {
  window.print()
}

const refreshHistory = async () => {
  historyList.value = (await api.listPoseSessions()) as any
}

const loadSession = async (id: number) => {
  analyzing.value = true
  try {
    currentSession.value = await api.getPoseSession(id)
    playbackRate.value = 1
    await nextTick()
    renderSessionCharts()
  } finally {
    analyzing.value = false
  }
}

const runDemo = async (exType: string) => {
  selectedExercise.value = exType
  analyzing.value = true
  try {
    currentSession.value = await api.analyzeDemoPose(exType)
    playbackRate.value = 1
    ElMessage.success(`${currentSession.value.exercise_label} 分析完成！`)
    await refreshHistory()
    await nextTick()
    renderSessionCharts()
  } finally {
    analyzing.value = false
  }
}

const handleFilePick = (uploadFile: any) => {
  pickedFile.value = uploadFile.raw || null
}

const submitUpload = async () => {
  if (!pickedFile.value) return
  analyzing.value = true
  try {
    const fd = new FormData()
    fd.append('exercise_type', selectedExercise.value)
    fd.append('file', pickedFile.value)
    currentSession.value = await api.analyzeUploadedVideo(fd)
    ElMessage.success(`分析完成！${currentSession.value.auto_classified ? '已自动识别为 ' + currentSession.value.exercise_label : ''}`)
    await refreshHistory()
    await nextTick()
    renderSessionCharts()
  } finally {
    analyzing.value = false
  }
}

const removeSession = async (id: number) => {
  await api.deletePoseSession(id)
  if (currentSession.value?.id === id) currentSession.value = null
  await refreshHistory()
  ElMessage.success('已删除评测记录')
}

const setSpeed = (rate: number) => {
  playbackRate.value = rate
  if (resultVideoRef.value) resultVideoRef.value.playbackRate = rate
}

const seekToError = (sec: number) => {
  const v = resultVideoRef.value
  if (!v) return
  v.currentTime = Math.max(0, sec - 0.15)
  v.playbackRate = 0.5
  playbackRate.value = 0.5
  v.play().catch(() => {})
  v.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

const renderSessionCharts = () => {
  if (!currentSession.value) return
  const series = currentSession.value.angle_series || []
  const reps = currentSession.value.rep_scores || []

  if (angleChartRef.value) {
    angleChart?.dispose()
    angleChart = echarts.init(angleChartRef.value)
    angleChart.setOption({
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, textStyle: { fontSize: 12 } },
      grid: { left: 50, right: 20, top: 34, bottom: 46 },
      xAxis: { type: 'category', data: series.map((p: any) => `${p.t}s`) },
      yAxis: { type: 'value', name: '角度(°)', min: 10, max: 185 },
      series: [
        {
          name: '原始未滤波角度',
          type: 'line',
          symbol: 'none',
          lineStyle: { width: 1.5, type: 'dashed', color: '#94a3b8' },
          data: series.map((p: any) => p.raw)
        },
        {
          name: 'One-Euro 滤波平滑角',
          type: 'line',
          symbol: 'none',
          smooth: true,
          lineStyle: { width: 2.5, color: '#0ea5e9' },
          data: series.map((p: any) => p.smooth)
        }
      ]
    })
  }

  if (repChartRef.value) {
    repChart?.dispose()
    repChart = echarts.init(repChartRef.value)
    const unitLabel = currentSession.value.exercise_type === 'plank' ? '段' : '次'
    repChart.setOption({
      tooltip: { trigger: 'axis' },
      grid: { left: 48, right: 20, top: 34, bottom: 32 },
      xAxis: { type: 'category', data: reps.map((r: any) => `第${r.rep_index}${unitLabel}`) },
      yAxis: { type: 'value', min: 0, max: 100, name: '分' },
      series: [
        {
          name: '评分',
          type: 'bar',
          barMaxWidth: 34,
          data: reps.map((r: any) => ({
            value: r.dtw_score,
            itemStyle: { color: r.is_valid ? '#10b981' : '#ef4444', borderRadius: [6, 6, 0, 0] }
          })),
          label: { show: true, position: 'top', formatter: '{c}分' }
        }
      ]
    })
  }
}

const startWebcam = async () => {
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: false })
    if (webcamVideoRef.value) webcamVideoRef.value.srcObject = mediaStream
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    wsConn = new WebSocket(`${proto}://${location.host}/api/pose/ws/realtime?exercise_type=${selectedExercise.value}`)
    wsConn.onopen = () => {
      webcamRunning.value = true
      lastSpokenRep = 0
      lastSpokenErrAt = 0
      speak(`已开启${labelMap[selectedExercise.value] || '运动'}实时姿态监测`)
      webcamHint.value = '已连接实时视觉分析引擎，请保持全身进入画面'
      const offscreen = document.createElement('canvas')
      offscreen.width = 480
      offscreen.height = 360
      const offCtx = offscreen.getContext('2d')

      sendTimer = window.setInterval(() => {
        if (!wsConn || wsConn.readyState !== WebSocket.OPEN || !webcamVideoRef.value || !offCtx) return
        if (waitingWsReply || webcamVideoRef.value.videoWidth === 0) return
        offCtx.drawImage(webcamVideoRef.value, 0, 0, 480, 360)
        const b64 = offscreen.toDataURL('image/jpeg', 0.65)
        waitingWsReply = true
        wsConn.send(JSON.stringify({ frame: b64 }))
      }, 100)
    }
    wsConn.onmessage = (evt) => {
      waitingWsReply = false
      const data = JSON.parse(evt.data)
      if (data.type !== 'result') return
      webcamHint.value = data.hud_hint || ''
      if (data.detected) {
        liveStats.value = {
          rep_count: data.rep_count,
          valid_reps: data.valid_reps,
          primary_angle: data.primary_angle,
          secondary_angle: data.secondary_angle,
          phase: data.phase,
          dtw_score: data.dtw_score
        }
        if (data.rep_count > lastSpokenRep) {
          lastSpokenRep = data.rep_count
          speak(`第 ${data.rep_count} 个`)
        } else if ((data.active_errors || []).length > 0 && Date.now() - lastSpokenErrAt > 3500) {
          lastSpokenErrAt = Date.now()
          speak(`注意，${data.active_errors[0]}`)
        }
        drawLiveSkeleton(data.landmarks, data.highlight_joints || [], (data.active_errors || []).length > 0)
      } else {
        clearCanvas()
      }
    }
    wsConn.onerror = () => {
      ElMessage.error('实时 WebSocket 连接失败，请确认后端服务正常运行')
      stopWebcam()
    }
  } catch (err: any) {
    ElMessage.error(`无法打开摄像头：${err?.message || '请检查浏览器相机权限'}`)
  }
}

const clearCanvas = () => {
  const c = webcamCanvasRef.value
  c?.getContext('2d')?.clearRect(0, 0, c.width, c.height)
}

const drawLiveSkeleton = (landmarks: Record<string, number[]>, highlightJoints: string[], hasErr: boolean) => {
  const c = webcamCanvasRef.value
  const v = webcamVideoRef.value
  if (!c || !v) return
  c.width = v.clientWidth || 640
  c.height = v.clientHeight || 480
  const ctx = c.getContext('2d')
  if (!ctx) return
  ctx.clearRect(0, 0, c.width, c.height)
  const hSet = new Set(highlightJoints)

  for (const [a, b] of SKELETON_EDGES) {
    const pa = landmarks[a]
    const pb = landmarks[b]
    if (!pa || !pb || pa[2] < 0.2 || pb[2] < 0.2) continue
    const isErrEdge = hasErr && (hSet.has(a) || hSet.has(b))
    ctx.strokeStyle = isErrEdge ? '#ef4444' : '#10b981'
    ctx.lineWidth = isErrEdge ? 5 : 3
    ctx.beginPath()
    ctx.moveTo(pa[0] * c.width, pa[1] * c.height)
    ctx.lineTo(pb[0] * c.width, pb[1] * c.height)
    ctx.stroke()
  }

  for (const [name, p] of Object.entries(landmarks)) {
    if (p[2] < 0.2) continue
    const isErrJ = hasErr && hSet.has(name)
    ctx.fillStyle = isErrJ ? '#ef4444' : '#38bdf8'
    ctx.beginPath()
    ctx.arc(p[0] * c.width, p[1] * c.height, isErrJ ? 7 : 5, 0, Math.PI * 2)
    ctx.fill()
  }
}

const resetWebcamAnalyzer = () => {
  if (wsConn && wsConn.readyState === WebSocket.OPEN) {
    wsConn.send(JSON.stringify({ action: 'reset', exercise_type: selectedExercise.value }))
    lastSpokenRep = 0
    liveStats.value = { rep_count: 0, valid_reps: 0, primary_angle: 0, secondary_angle: 0, phase: 'READY', dtw_score: 0 }
  }
}

const stopWebcam = () => {
  webcamRunning.value = false
  waitingWsReply = false
  if (sendTimer) {
    clearInterval(sendTimer)
    sendTimer = null
  }
  if (wsConn) {
    wsConn.close()
    wsConn = null
  }
  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop())
    mediaStream = null
  }
  clearCanvas()
}

const handleResize = () => {
  angleChart?.resize()
  repChart?.resize()
}

onMounted(async () => {
  await refreshHistory()
  if (historyList.value.length > 0) await loadSession(historyList.value[0].id)
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  stopWebcam()
  window.removeEventListener('resize', handleResize)
  angleChart?.dispose()
  repChart?.dispose()
})
</script>

<style scoped>
.header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 18px;
  gap: 14px;
  flex-wrap: wrap;
}

.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.action-panel {
  margin-bottom: 20px;
}

.panel-desc {
  font-size: 13px;
  color: #475569;
  margin-bottom: 14px;
}

.demo-cards {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.demo-card {
  border: 1.5px solid #e2e8f0;
  border-radius: 12px;
  padding: 12px;
  cursor: pointer;
  transition: all 0.18s;
  background: #f8fafc;
  display: flex;
  flex-direction: column;
}

.demo-card:hover,
.demo-card.selected {
  border-color: #0ea5e9;
  background: #f0f9ff;
}

.demo-card-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  gap: 4px;
}

.demo-name {
  font-size: 14px;
  font-weight: 700;
  color: #0f172a;
}

.demo-metrics {
  font-size: 12px;
  color: #64748b;
  line-height: 1.5;
  flex: 1;
}

.upload-bar,
.webcam-toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.webcam-toolbar {
  margin-bottom: 14px;
}

.hint-line {
  margin-top: 10px;
  font-size: 12px;
  color: #64748b;
}

.webcam-status {
  font-size: 13px;
  color: #0284c7;
  font-weight: 500;
}

.webcam-stage {
  display: grid;
  grid-template-columns: 1.6fr 1fr;
  gap: 16px;
}

.cam-box {
  position: relative;
  background: #0f172a;
  border-radius: 12px;
  overflow: hidden;
  min-height: 340px;
}

.cam-video {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.cam-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.cam-metrics {
  display: grid;
  grid-template-columns: 1fr;
  gap: 10px;
}

.mini-kpi {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 12px 16px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 13px;
  color: #475569;
}

.mini-kpi strong {
  font-size: 18px;
  color: #0f172a;
}

.result-banner {
  margin-bottom: 18px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.banner-summary {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.prob-strip {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  font-size: 12px;
  color: #475569;
}

.summary-text {
  font-size: 14px;
  font-weight: 500;
  color: #1e293b;
}

.banner-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.metric-pill {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 12px 14px;
}

.m-label {
  display: block;
  font-size: 12px;
  color: #64748b;
  margin-bottom: 4px;
}

.m-val {
  font-size: 24px;
  color: #0f172a;
}

.c-green {
  color: #10b981;
}
.c-warn {
  color: #f59e0b;
}
.c-blue {
  color: #0ea5e9;
}

.split-grid {
  display: grid;
  grid-template-columns: 1.15fr 1fr;
  gap: 18px;
  margin-bottom: 18px;
}

.video-shell {
  background: #0b1120;
  border-radius: 10px;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
}

.result-video {
  width: 100%;
  max-height: 440px;
  display: block;
}

.video-meta {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: #64748b;
  margin-top: 10px;
}

.right-charts {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.angle-chart {
  height: 205px;
}

.rep-chart {
  height: 175px;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
  flex-wrap: wrap;
  gap: 8px;
}

.card-title {
  font-size: 15px;
  font-weight: 700;
}

.sub-tip {
  font-size: 12px;
  color: #64748b;
}

.error-gallery-card {
  margin-bottom: 18px;
}

.error-cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(310px, 1fr));
  gap: 16px;
}

.err-card {
  border: 1px solid #fecaca;
  background: #fffbfb;
  border-radius: 12px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.err-img-wrap {
  position: relative;
  background: #0f172a;
  height: 195px;
}

.err-img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.err-time-badge {
  position: absolute;
  right: 10px;
  top: 10px;
  background: rgba(15, 23, 42, 0.85);
  color: #f8fafc;
  font-size: 11px;
  padding: 3px 8px;
  border-radius: 999px;
}

.err-body {
  padding: 12px 14px;
}

.err-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.err-name {
  font-size: 14px;
  font-weight: 700;
  color: #7f1d1d;
}

.err-measure {
  font-size: 12px;
  color: #475569;
  margin-bottom: 6px;
}

.err-suggestion {
  font-size: 12px;
  color: #64748b;
  line-height: 1.5;
}

@media (max-width: 1280px) {
  .demo-cards {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 1100px) {
  .demo-cards,
  .split-grid,
  .webcam-stage,
  .banner-metrics {
    grid-template-columns: 1fr;
  }
}
</style>
