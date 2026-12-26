<template>
  <div class="report-page" v-loading="loading">
    <div class="header-row">
      <div>
        <h2 class="page-title">健康风险预警中心与结构化运动处方</h2>
        <p class="page-subtitle">
          基于 Scikit-learn 孤立森林（IsolationForest）+ EWMA 动态基线的个体化异常检测与可溯源规则周报
        </p>
      </div>
      <div style="display: flex; gap: 10px" class="no-print">
        <el-button plain @click="exportPdf">导出 PDF 周报</el-button>
        <el-button type="danger" @click="triggerDetect">
          <el-icon style="margin-right: 6px"><Refresh /></el-icon>
          重新运行孤立森林异常检测
        </el-button>
      </div>
    </div>

    <!-- 异常风险预警列表 -->
    <div class="panel-card" style="margin-bottom: 20px">
      <div class="card-head">
        <span class="card-title">智能检测出的健康异常预警（{{ alerts.length }} 条）</span>
        <el-tag size="small" type="info">特征维度：静息心率 + 睡眠时长 + 当日 TRIMP + 日步数</el-tag>
      </div>

      <el-empty v-if="!alerts.length" description="暂未检测到显著生理指标异常" :image-size="60" />

      <div v-else class="alert-cards">
        <div
          v-for="al in alerts"
          :key="al.id"
          class="alert-item"
          :class="{ resolved: al.is_resolved, high: al.risk_level === 'HIGH' && !al.is_resolved }"
        >
          <div class="al-top">
            <div class="al-left">
              <el-tag
                :type="al.is_resolved ? 'info' : al.risk_level === 'HIGH' ? 'danger' : 'warning'"
                size="small"
                effect="dark"
              >
                {{ al.is_resolved ? '已确认' : al.risk_level === 'HIGH' ? '高危预警' : '中危关注' }}
              </el-tag>
              <span class="al-title">{{ al.title }}</span>
              <span class="al-date">{{ al.metric_date }}</span>
            </div>
            <div class="al-right">
              <span class="score-chip">风险分 {{ al.anomaly_score }} · {{ al.algorithm }}</span>
              <el-button size="small" plain @click="toggleResolve(al.id)">
                {{ al.is_resolved ? '重新标记未处理' : '标记已处理' }}
              </el-button>
            </div>
          </div>
          <div class="al-desc"><strong>异常归因：</strong>{{ al.description }}</div>
          <div class="al-sug"><strong>处置建议：</strong>{{ al.suggestion }}</div>
        </div>
      </div>
    </div>

    <!-- 结构化个人健康与运动处方周报 -->
    <div class="report-grid" v-if="report">
      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">确定性规则引擎周报建议</span>
          <el-tag size="small" type="success">可溯源 · 零黑盒幻觉</el-tag>
        </div>

        <div class="note-banner">{{ report.engine_note }}</div>

        <div class="rec-list">
          <div v-for="(rec, idx) in report.recommendations" :key="idx" class="rec-card">
            <div class="rec-head">
              <span class="rec-cat">{{ rec.category }}</span>
              <span class="rec-src">依据：{{ rec.rule_source }}</span>
            </div>
            <div class="rec-body">{{ rec.content }}</div>
          </div>
        </div>
      </div>

      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">自适应下周 7 日训练与恢复计划</span>
          <el-tag size="small" :type="report.kpis.tsb_balance < -12 ? 'warning' : 'primary'">
            当前 TSB：{{ report.kpis.tsb_balance }}（{{ report.kpis.fatigue_status }}）
          </el-tag>
        </div>

        <el-table :data="report.weekly_plan" size="small" stripe>
          <el-table-column prop="day" label="日期" width="70" />
          <el-table-column prop="focus" label="训练与恢复安排" />
          <el-table-column prop="intensity" label="目标强度" width="95">
            <template #default="{ row }">
              <el-tag size="small" effect="plain">{{ row.intensity }}</el-tag>
            </template>
          </el-table-column>
        </el-table>

        <div class="weak-box" v-if="report.top_pose_errors?.length">
          <div class="weak-title">近期视觉分析高频错误短板汇总</div>
          <div class="weak-tags">
            <el-tag v-for="e in report.top_pose_errors" :key="e.name" type="danger" effect="light">
              {{ e.name }} × {{ e.count }}
            </el-tag>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const loading = ref(false)
const alerts = ref<any[]>([])
const report = ref<any>(null)

const loadAll = async () => {
  loading.value = true
  try {
    const [alRes, repRes]: any = await Promise.all([api.listAlerts(), api.getWeeklyReport()])
    alerts.value = alRes
    report.value = repRes
  } finally {
    loading.value = false
  }
}

const triggerDetect = async () => {
  loading.value = true
  try {
    const res: any = await api.runAnomalyDetect()
    alerts.value = res.alerts
    report.value = await api.getWeeklyReport()
    ElMessage.success(`孤立森林异常检测完成，共检出 ${res.detected_count} 条异常记录`)
  } finally {
    loading.value = false
  }
}

const exportPdf = () => {
  window.print()
}

const toggleResolve = async (id: number) => {
  await api.toggleResolveAlert(id)
  await loadAll()
}

onMounted(loadAll)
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

.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
  flex-wrap: wrap;
  gap: 8px;
}

.card-title {
  font-size: 15px;
  font-weight: 700;
}

.alert-cards {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.alert-item {
  border: 1px solid #fed7aa;
  background: #fffbeb;
  border-radius: 12px;
  padding: 14px 16px;
}

.alert-item.high {
  border-color: #fecaca;
  background: #fef2f2;
}

.alert-item.resolved {
  border-color: #e2e8f0;
  background: #f8fafc;
  opacity: 0.78;
}

.al-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}

.al-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.al-title {
  font-size: 15px;
  font-weight: 700;
  color: #0f172a;
}

.al-date {
  font-size: 12px;
  color: #64748b;
}

.al-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

.score-chip {
  font-size: 12px;
  color: #475569;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  padding: 3px 9px;
  border-radius: 999px;
}

.al-desc,
.al-sug {
  font-size: 13px;
  color: #334155;
  line-height: 1.6;
}

.report-grid {
  display: grid;
  grid-template-columns: 1.15fr 1fr;
  gap: 18px;
}

.note-banner {
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  color: #065f46;
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 12px;
  margin-bottom: 14px;
}

.rec-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.rec-card {
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 12px 14px;
  background: #f8fafc;
}

.rec-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
  flex-wrap: wrap;
  gap: 6px;
}

.rec-cat {
  font-size: 14px;
  font-weight: 700;
  color: #0f172a;
}

.rec-src {
  font-size: 11px;
  color: #0284c7;
}

.rec-body {
  font-size: 13px;
  color: #334155;
  line-height: 1.6;
}

.weak-box {
  margin-top: 16px;
  padding: 12px;
  background: #fff1f2;
  border-radius: 10px;
  border: 1px solid #fecdd3;
}

.weak-title {
  font-size: 13px;
  font-weight: 700;
  color: #9f1239;
  margin-bottom: 8px;
}

.weak-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

@media (max-width: 1100px) {
  .report-grid {
    grid-template-columns: 1fr;
  }
}
</style>
