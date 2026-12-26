<template>
  <div class="dashboard-page" v-loading="loading">
    <div class="header-row">
      <div>
        <h2 class="page-title">综合健康与运动驾驶舱</h2>
        <p class="page-subtitle">
          聚合多源穿戴生理指标、视觉运动姿态评分与 Banister 体能负荷平衡模型
        </p>
      </div>
      <div class="quick-actions">
        <el-button type="primary" @click="router.push('/pose')">
          <el-icon style="margin-right: 6px"><VideoCamera /></el-icon>
          进入视觉运动姿态分析
        </el-button>
        <el-button @click="router.push('/track')">
          <el-icon style="margin-right: 6px"><MapLocation /></el-icon>
          查看 GPX 轨迹负荷
        </el-button>
      </div>
    </div>

    <!-- 顶部 4 张核心 KPI 卡片 -->
    <div class="kpi-grid" v-if="overview">
      <div class="panel-card kpi-card">
        <div class="kpi-label">今日热量平衡 (摄入 / 消耗)</div>
        <div class="kpi-value kpi-num">
          {{ Math.round(overview.kpis.today_calories_in) }}
          <span class="kpi-sep">/</span>
          <span class="accent-green">{{ Math.round(overview.kpis.today_calories_out) }}</span>
          <span class="kpi-unit">kcal</span>
        </div>
        <div class="kpi-foot">
          目标摄入 {{ overview.user.body_metrics.target_kcal }} kcal · BMI
          {{ overview.user.body_metrics.bmi }} ({{ overview.user.body_metrics.bmi_label }})
        </div>
      </div>

      <div class="panel-card kpi-card">
        <div class="kpi-label">最新视觉动作 DTW 评分</div>
        <div class="kpi-value kpi-num accent-blue">
          {{ overview.kpis.latest_pose_score !== null ? overview.kpis.latest_pose_score : '--' }}
          <span class="kpi-unit">分</span>
        </div>
        <div class="kpi-foot">
          累计完成 {{ overview.kpis.pose_session_count }} 次视频姿态评测
          <el-link type="primary" :underline="false" style="margin-left: 6px" @click="router.push('/pose')">
            去评测 →
          </el-link>
        </div>
      </div>

      <div class="panel-card kpi-card">
        <div class="kpi-label">TSB 体能状态平衡值</div>
        <div
          class="kpi-value kpi-num"
          :class="overview.kpis.tsb_balance < -12 ? 'accent-red' : 'accent-green'"
        >
          {{ overview.kpis.tsb_balance > 0 ? '+' : '' }}{{ overview.kpis.tsb_balance }}
        </div>
        <div class="kpi-foot">
          当前状态：<strong>{{ overview.kpis.fatigue_status }}</strong>
        </div>
      </div>

      <div class="panel-card kpi-card">
        <div class="kpi-label">孤立森林待处理预警</div>
        <div
          class="kpi-value kpi-num"
          :class="overview.kpis.unresolved_alerts > 0 ? 'accent-red' : 'accent-green'"
        >
          {{ overview.kpis.unresolved_alerts }}
          <span class="kpi-unit">条</span>
        </div>
        <div class="kpi-foot">
          IsolationForest + EWMA 多维基线监测
          <el-link type="danger" :underline="false" style="margin-left: 6px" @click="router.push('/report')">
            查看 →
          </el-link>
        </div>
      </div>
    </div>

    <!-- 中部双图表 -->
    <div class="chart-grid">
      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">近 14 日能量平衡与体重预测（含未来 14 天回归曲线）</span>
          <el-tag size="small" type="info" v-if="overview?.weight_forecast">
            预计周变化 {{ overview.weight_forecast.weekly_delta_kg > 0 ? '+' : '' }}{{ overview.weight_forecast.weekly_delta_kg }} kg
          </el-tag>
        </div>
        <div ref="calChartRef" class="chart-box"></div>
      </div>

      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">近 14 日静息心率与睡眠恢复曲线</span>
          <el-tag size="small" type="warning">异常基线监测源</el-tag>
        </div>
        <div ref="hrChartRef" class="chart-box"></div>
      </div>
    </div>

    <!-- 底部最近分析与风险告警 -->
    <div class="bottom-grid" v-if="overview">
      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">最近视觉运动姿态评测</span>
          <el-button link type="primary" @click="router.push('/pose')">发起新评测</el-button>
        </div>
        <el-empty
          v-if="!overview.recent_poses.length"
          description="尚未运行视觉姿态分析，点击右上角进入分析台一键体验"
          :image-size="68"
        />
        <el-table v-else :data="overview.recent_poses" size="small" stripe>
          <el-table-column prop="exercise_type" label="动作" width="90">
            <template #default="{ row }">{{ labelMap[row.exercise_type] || row.exercise_type }}</template>
          </el-table-column>
          <el-table-column label="有效 / 总次数" width="110">
            <template #default="{ row }">
              <strong>{{ row.valid_reps }}</strong> / {{ row.total_reps }} 次
            </template>
          </el-table-column>
          <el-table-column prop="dtw_score" label="DTW 评分" width="95">
            <template #default="{ row }">
              <el-tag :type="row.dtw_score >= 82 ? 'success' : 'warning'" size="small">
                {{ row.dtw_score }} 分
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="error_count" label="错姿抓拍" width="90">
            <template #default="{ row }">{{ row.error_count }} 处</template>
          </el-table-column>
          <el-table-column prop="calories_burned" label="消耗">
            <template #default="{ row }">{{ row.calories_burned }} kcal</template>
          </el-table-column>
        </el-table>
      </div>

      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">重点健康风险预警</span>
          <el-button link type="danger" @click="router.push('/report')">进入预警中心</el-button>
        </div>
        <el-empty v-if="!overview.top_alerts.length" description="近期生理指标稳定，暂无异常预警" :image-size="68" />
        <div v-else class="alert-list">
          <div v-for="al in overview.top_alerts" :key="al.id" class="alert-row">
            <el-tag :type="al.risk_level === 'HIGH' ? 'danger' : 'warning'" size="small" effect="dark">
              {{ al.risk_level === 'HIGH' ? '高危' : '中危' }}
            </el-tag>
            <div class="alert-info">
              <div class="alert-title">{{ al.title }}</div>
              <div class="alert-meta">日期：{{ al.metric_date }} · 孤立森林风险分 {{ al.anomaly_score }}</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { api } from '../api'

const router = useRouter()
const loading = ref(false)
const overview = ref<any>(null)
const calChartRef = ref<HTMLElement>()
const hrChartRef = ref<HTMLElement>()
let calChart: echarts.ECharts | null = null
let hrChart: echarts.ECharts | null = null

const labelMap: Record<string, string> = {
  squat: '标准深蹲',
  pushup: '标准俯卧撑',
  curl: '哑铃弯举',
  jumping_jack: '标准开合跳',
  plank: '平板支撑'
}

const renderCharts = () => {
  if (!overview.value) return
  const rows = overview.value.trend_14d || []
  const fcPts = overview.value.weight_forecast?.points || []
  const dates = [...rows.map((r: any) => r.date.slice(5)), ...fcPts.slice(0, 7).map((p: any) => p.date.slice(5))]
  const calIn = [...rows.map((r: any) => r.calories_in), ...Array(Math.min(7, fcPts.length)).fill(null)]
  const calOut = [...rows.map((r: any) => r.calories_out), ...Array(Math.min(7, fcPts.length)).fill(null)]
  const realWeights = [...rows.map((r: any) => r.weight_kg), ...Array(Math.min(7, fcPts.length)).fill(null)]
  const lastRealIdx = rows.length - 1
  const predWeights = [
    ...Array(Math.max(0, lastRealIdx)).fill(null),
    rows[lastRealIdx]?.weight_kg ?? null,
    ...fcPts.slice(0, 7).map((p: any) => p.predicted_weight_kg)
  ]

  if (calChartRef.value) {
    calChart?.dispose()
    calChart = echarts.init(calChartRef.value)
    calChart.setOption({
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, textStyle: { fontSize: 12 } },
      grid: { left: 50, right: 50, top: 34, bottom: 42 },
      xAxis: { type: 'category', data: dates },
      yAxis: [
        { type: 'value', name: 'kcal', splitLine: { lineStyle: { type: 'dashed' } } },
        { type: 'value', name: '体重(kg)', min: (v: any) => Math.floor(v.min - 1), max: (v: any) => Math.ceil(v.max + 1) }
      ],
      series: [
        {
          name: '热量摄入',
          type: 'bar',
          barMaxWidth: 12,
          itemStyle: { color: '#38bdf8', borderRadius: [4, 4, 0, 0] },
          data: calIn
        },
        {
          name: '热量消耗',
          type: 'bar',
          barMaxWidth: 12,
          itemStyle: { color: '#10b981', borderRadius: [4, 4, 0, 0] },
          data: calOut
        },
        {
          name: '实测体重',
          type: 'line',
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 5,
          lineStyle: { width: 2.5, color: '#6366f1' },
          itemStyle: { color: '#6366f1' },
          data: realWeights
        },
        {
          name: 'OLS预测体重',
          type: 'line',
          yAxisIndex: 1,
          smooth: true,
          symbolSize: 5,
          lineStyle: { width: 2, type: 'dashed', color: '#f59e0b' },
          itemStyle: { color: '#f59e0b' },
          data: predWeights
        }
      ]
    })
  }

  if (hrChartRef.value) {
    hrChart?.dispose()
    hrChart = echarts.init(hrChartRef.value)
    hrChart.setOption({
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, textStyle: { fontSize: 12 } },
      grid: { left: 48, right: 48, top: 34, bottom: 42 },
      xAxis: { type: 'category', data: dates },
      yAxis: [
        { type: 'value', name: 'bpm', min: 48, max: 82, splitLine: { lineStyle: { type: 'dashed' } } },
        { type: 'value', name: '睡眠(h)', min: 3, max: 10 }
      ],
      series: [
        {
          name: '静息心率',
          type: 'line',
          smooth: true,
          lineStyle: { width: 2.5, color: '#ef4444' },
          itemStyle: { color: '#ef4444' },
          areaStyle: { color: 'rgba(239, 68, 68, 0.08)' },
          data: rows.map((r: any) => r.resting_hr)
        },
        {
          name: '睡眠时长',
          type: 'bar',
          yAxisIndex: 1,
          barMaxWidth: 16,
          itemStyle: { color: '#818cf8', borderRadius: [4, 4, 0, 0] },
          data: rows.map((r: any) => r.sleep_hours)
        }
      ]
    })
  }
}

const handleResize = () => {
  calChart?.resize()
  hrChart?.resize()
}

onMounted(async () => {
  loading.value = true
  try {
    overview.value = await api.getOverview()
    await nextTick()
    renderCharts()
  } finally {
    loading.value = false
  }
  window.addEventListener('resize', handleResize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize)
  calChart?.dispose()
  hrChart?.dispose()
})
</script>

<style scoped>
.header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
  gap: 16px;
  flex-wrap: wrap;
}

.quick-actions {
  display: flex;
  gap: 10px;
}

.kpi-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}

.kpi-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.kpi-label {
  font-size: 13px;
  color: #64748b;
  font-weight: 500;
}

.kpi-value {
  font-size: 28px;
  color: #0f172a;
}

.kpi-sep {
  color: #cbd5e1;
  margin: 0 3px;
  font-weight: 400;
}

.kpi-unit {
  font-size: 13px;
  color: #64748b;
  font-weight: 500;
  margin-left: 4px;
}

.kpi-foot {
  font-size: 12px;
  color: #64748b;
}

.accent-green {
  color: #10b981;
}
.accent-blue {
  color: #0ea5e9;
}
.accent-red {
  color: #ef4444;
}

.chart-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 18px;
  margin-bottom: 20px;
}

.bottom-grid {
  display: grid;
  grid-template-columns: 1.35fr 1fr;
  gap: 18px;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 14px;
}

.card-title {
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
}

.chart-box {
  width: 100%;
  height: 270px;
}

.alert-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.alert-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px;
  border-radius: 10px;
  background: #fef2f2;
  border: 1px solid #fecaca;
}

.alert-title {
  font-size: 14px;
  font-weight: 600;
  color: #7f1d1d;
}

.alert-meta {
  font-size: 12px;
  color: #991b1b;
  margin-top: 3px;
}

@media (max-width: 1180px) {
  .kpi-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .chart-grid,
  .bottom-grid {
    grid-template-columns: 1fr;
  }
}
</style>
