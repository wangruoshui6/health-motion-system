<template>
  <div class="health-page" v-loading="loading">
    <div class="header-row">
      <div>
        <h2 class="page-title">拍照食物识热量 · 健康档案与多源数据</h2>
        <p class="page-subtitle">
          本地 Chinese-CLIP (ONNX INT8) 检索 76 种中餐/健身菜品 + OpenCV 份量分割估算 + 营养素占比核算 + 多源穿戴数据接入
        </p>
      </div>
      <div class="action-btns">
        <el-upload :auto-upload="false" :show-file-list="false" accept=".csv" :on-change="importCsv">
          <el-button>导入穿戴设备 CSV</el-button>
        </el-upload>
        <el-button type="primary" @click="replayFitbit">回放 28 天 Fitbit 数据集</el-button>
      </div>
    </div>

    <!-- 新增核心亮点：本地拍照食物识别热量引擎 -->
    <div class="panel-card food-vision-card" v-loading="foodRecognizing">
      <div class="card-head">
        <div>
          <span class="card-title">📸 拍照食物识别热量（纯本地多模态视觉 · 零大模型 API）</span>
          <el-tag size="small" type="success" style="margin-left: 8px">
            {{ foodEngineStatus.ready ? `已就绪 · ${foodEngineStatus.catalog_size} 种菜品` : '模型加载中' }}
          </el-tag>
        </div>
        <div class="vision-btns">
          <el-upload
            :auto-upload="false"
            :show-file-list="false"
            accept="image/*"
            capture="environment"
            :on-change="handleFoodImagePick"
          >
            <el-button type="primary">上传食物照片 / 手机拍照</el-button>
          </el-upload>
          <el-button v-if="!camOpen" @click="openFoodCamera">打开电脑摄像头拍照</el-button>
          <el-button v-else type="success" @click="snapFoodCamera">拍摄并识别</el-button>
          <el-button v-if="camOpen" type="danger" plain @click="closeFoodCamera">关闭相机</el-button>
        </div>
      </div>

      <!-- 摄像头取景框 -->
      <div v-if="camOpen" class="cam-preview-wrap">
        <video ref="foodVideoRef" autoplay playsinline muted class="food-cam-video"></video>
      </div>

      <!-- 识别结果左右分屏 -->
      <div v-if="foodResult" class="food-result-grid">
        <div class="food-img-panel">
          <div class="img-tabs">
            <el-radio-group v-model="imgViewMode" size="small">
              <el-radio-button value="overlay">OpenCV 分割标注图</el-radio-button>
              <el-radio-button value="raw">原始照片</el-radio-button>
            </el-radio-group>
            <span class="roi-badge">
              耗时 {{ foodResult.latency_ms }} ms · 餐盘占比 {{ foodResult.portion.area_ratio_pct }}%（{{ foodResult.portion.portion_label }}）
            </span>
          </div>
          <img
            :src="imgViewMode === 'overlay' ? foodResult.overlay_image_url : foodResult.raw_image_url"
            alt="食物识别预览"
            class="food-preview-img"
          />
        </div>

        <div class="food-detail-panel">
          <div class="top5-title">Top-5 中文语义匹配候选（点击可切换菜品）：</div>
          <div class="cand-list">
            <div
              v-for="cand in foodResult.candidates"
              :key="cand.name"
              class="cand-row"
              :class="{ active: selectedCand?.name === cand.name }"
              @click="selectCandidate(cand)"
            >
              <div class="cand-head">
                <span class="cand-name">{{ cand.name }}</span>
                <span class="cand-meta">{{ cand.category }} · {{ cand.kcal_per_100g }} kcal/100g</span>
                <strong class="cand-conf">{{ cand.confidence_pct }}%</strong>
              </div>
              <el-progress
                :percentage="Math.min(100, cand.confidence_pct)"
                :show-text="false"
                :stroke-width="6"
                :color="selectedCand?.name === cand.name ? '#10b981' : '#38bdf8'"
              />
            </div>
          </div>

          <div class="portion-adjust" v-if="selectedCand">
            <div class="adjust-top">
              <span>已选：<strong>{{ selectedCand.name }}</strong>（建议 {{ foodResult.portion.suggested_grams }}g，可拖动微调）</span>
              <span class="est-kcal kpi-num">{{ liveEstNutrition.calories }} kcal</span>
            </div>
            <el-slider v-model="adjustGrams" :min="20" :max="800" :step="10" show-input />
            <div class="macro-mini-row">
              <span class="m-chip p">蛋白质 {{ liveEstNutrition.protein_g }} g</span>
              <span class="m-chip c">碳水 {{ liveEstNutrition.carbs_g }} g</span>
              <span class="m-chip f">脂肪 {{ liveEstNutrition.fat_g }} g</span>
              <el-select v-model="scanMealType" size="small" style="width: 82px">
                <el-option label="早餐" value="breakfast" />
                <el-option label="午餐" value="lunch" />
                <el-option label="晚餐" value="dinner" />
                <el-option label="加餐" value="snack" />
              </el-select>
              <el-button type="success" size="small" @click="logRecognizedFood">
                一键记入今日饮食
              </el-button>
            </div>
          </div>
        </div>
      </div>

      <div v-else-if="!camOpen" class="food-empty-tip">
        支持拍摄或上传任意中餐/健身餐照片（白米饭、番茄炒蛋、鸡胸肉、西兰花、牛肉面、麻辣烫、香蕉、汉堡、拿铁等 76 类），纯本地 ONNX 毫秒级识别并自动估算餐盘份量与热量。
        <br />
        <small style="color: #0369a1">提示：当前模型面向单主体菜品识别，建议单道菜居中拍摄；多菜餐盘可分次拍摄录入以获得更高准确度。</small>
      </div>
    </div>

    <div class="top-grid">
      <!-- 生理基线表单 + 代谢指标 -->
      <div class="panel-card">
        <div class="card-head">
          <span class="card-title">个人生理基线与代谢评估</span>
          <el-tag type="success" size="small" v-if="bodyMetrics">
            BMI {{ bodyMetrics.bmi }} ({{ bodyMetrics.bmi_label }})
          </el-tag>
        </div>

        <el-form :model="profileForm" label-width="90px" size="small">
          <div class="form-grid">
            <el-form-item label="性别">
              <el-select v-model="profileForm.gender" style="width: 100%">
                <el-option label="男" value="male" />
                <el-option label="女" value="female" />
              </el-select>
            </el-form-item>
            <el-form-item label="年龄">
              <el-input-number v-model="profileForm.age" :min="12" :max="90" style="width: 100%" />
            </el-form-item>
            <el-form-item label="身高(cm)">
              <el-input-number v-model="profileForm.height_cm" :min="120" :max="230" :step="0.5" style="width: 100%" />
            </el-form-item>
            <el-form-item label="体重(kg)">
              <el-input-number v-model="profileForm.weight_kg" :min="35" :max="180" :step="0.2" style="width: 100%" />
            </el-form-item>
            <el-form-item label="静息心率">
              <el-input-number v-model="profileForm.resting_hr" :min="40" :max="100" style="width: 100%" />
            </el-form-item>
            <el-form-item label="日常活动量">
              <el-select v-model="profileForm.activity_level" style="width: 100%">
                <el-option label="久坐办公" value="sedentary" />
                <el-option label="轻度活动" value="light" />
                <el-option label="中等规律运动" value="moderate" />
                <el-option label="高频高强度训练" value="active" />
              </el-select>
            </el-form-item>
          </div>
          <el-form-item label="健康目标">
            <el-radio-group v-model="profileForm.target_goal">
              <el-radio value="fat_loss">科学减脂</el-radio>
              <el-radio value="maintain">保持体能</el-radio>
              <el-radio value="muscle_gain">增肌塑形</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-button type="primary" size="small" @click="saveProfile">保存并重算代谢指标</el-button>
        </el-form>

        <div class="meta-box" v-if="bodyMetrics">
          <div class="meta-item">
            <span>基础代谢 BMR</span>
            <strong class="kpi-num">{{ bodyMetrics.bmr }} kcal</strong>
          </div>
          <div class="meta-item">
            <span>每日总消耗 TDEE</span>
            <strong class="kpi-num">{{ bodyMetrics.tdee }} kcal</strong>
          </div>
          <div class="meta-item">
            <span>建议目标摄入</span>
            <strong class="kpi-num c-green">{{ bodyMetrics.target_kcal }} kcal</strong>
          </div>
        </div>
      </div>

      <!-- 今日饮食记录 + 三大营养素环形占比图 -->
      <div class="panel-card">
        <div class="card-head">
          <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap">
            <span class="card-title">饮食热量与三大营养素供能占比</span>
            <el-date-picker
              v-model="selectedDietDate"
              type="date"
              size="small"
              value-format="YYYY-MM-DD"
              :clearable="false"
              style="width: 132px"
              @change="onDietDateChange"
            />
          </div>
          <span class="diet-total">当日合计：<strong>{{ totalDietKcal }}</strong> kcal</span>
        </div>

        <div class="diet-macro-wrap">
          <div ref="macroChartRef" class="macro-chart"></div>
          <div class="macro-summary">
            <div>蛋白质：<strong>{{ macroTotals.p }} g</strong>（目标 ~{{ targetProteinG }} g）</div>
            <div>碳水：<strong>{{ macroTotals.c }} g</strong></div>
            <div>脂肪：<strong>{{ macroTotals.f }} g</strong></div>
            <div class="macro-tip">供能比按 4/4/9 kcal/g 换算</div>
          </div>
        </div>

        <div class="diet-form">
          <el-select v-model="dietForm.meal_type" size="small" style="width: 82px">
            <el-option label="早餐" value="breakfast" />
            <el-option label="午餐" value="lunch" />
            <el-option label="晚餐" value="dinner" />
            <el-option label="加餐" value="snack" />
          </el-select>
          <el-select
            v-model="dietForm.food_name"
            filterable
            allow-create
            placeholder="选择或输入食物"
            size="small"
            style="flex: 1"
          >
            <el-option
              v-for="f in foods"
              :key="f.name"
              :label="`${f.name} (${f.kcal_per_100g}kcal/100g)`"
              :value="f.name"
            />
          </el-select>
          <el-input-number v-model="dietForm.grams" :min="10" :max="1000" :step="20" size="small" style="width: 105px" />
          <el-button type="primary" size="small" @click="addDiet">记录(g)</el-button>
        </div>

        <div class="table-scroll">
          <el-table :data="dietList" size="small" max-height="220" stripe>
            <el-table-column prop="meal_type" label="餐次" width="66">
              <template #default="{ row }">{{ mealMap[row.meal_type] || row.meal_type }}</template>
            </el-table-column>
            <el-table-column prop="food_name" label="食物" min-width="115" />
            <el-table-column prop="grams" label="克重" width="60" />
            <el-table-column prop="calories" label="热量" width="70" />
            <el-table-column label="蛋/碳/脂" width="115">
              <template #default="{ row }">{{ row.protein_g }}/{{ row.carbs_g }}/{{ row.fat_g }}g</template>
            </el-table-column>
            <el-table-column width="52">
              <template #default="{ row }">
                <el-button link type="danger" @click="delDiet(row.id)">删</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </div>
    </div>

    <!-- 多源生理时序数据明细表 -->
    <div class="panel-card" style="margin-top: 18px">
      <div class="card-head">
        <span class="card-title">多源每日健康监测明细（近 14 日）</span>
        <span class="csv-tip">CSV 支持列名：date, steps, sleep_hours, resting_hr, weight_kg</span>
      </div>
      <div class="table-scroll">
        <el-table :data="dailyMetrics.slice(-14).reverse()" size="small" stripe>
          <el-table-column prop="metric_date" label="日期" width="110" />
          <el-table-column prop="steps" label="日步数" width="90" />
          <el-table-column prop="sleep_hours" label="总睡眠(h)" width="90">
            <template #default="{ row }">
              <span :style="{ color: row.sleep_hours < 6 ? '#ef4444' : '' }">{{ row.sleep_hours }} h</span>
            </template>
          </el-table-column>
          <el-table-column prop="avg_resting_hr" label="静息心率" width="95">
            <template #default="{ row }">
              <span :style="{ color: row.avg_resting_hr >= 68 ? '#ef4444' : '' }">{{ row.avg_resting_hr }} bpm</span>
            </template>
          </el-table-column>
          <el-table-column prop="weight_kg" label="体重(kg)" width="85" />
          <el-table-column prop="calories_in" label="摄入(kcal)" width="95" />
          <el-table-column prop="calories_out" label="消耗(kcal)" width="95" />
          <el-table-column prop="data_source" label="数据来源" min-width="125">
            <template #default="{ row }">
              <el-tag size="small" type="info">{{ sourceMap[row.data_source] || row.data_source }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const loading = ref(false)
const profileForm = ref<any>({
  gender: 'male',
  age: 22,
  height_cm: 176,
  weight_kg: 69.2,
  resting_hr: 59,
  activity_level: 'moderate',
  target_goal: 'fat_loss'
})
const bodyMetrics = ref<any>(null)
const foods = ref<any[]>([])
const dietList = ref<any[]>([])
const dailyMetrics = ref<any[]>([])
const dietForm = ref({ meal_type: 'lunch', food_name: '水煮鸡胸肉', grams: 150 })
const getTodayStr = () => {
  const now = new Date()
  const y = now.getFullYear()
  const m = String(now.getMonth() + 1).padStart(2, '0')
  const d = String(now.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}
const selectedDietDate = ref(getTodayStr())

// 拍照识食状态
const foodEngineStatus = ref({ ready: false, catalog_size: 76 })
const foodRecognizing = ref(false)
const foodResult = ref<any>(null)
const selectedCand = ref<any>(null)
const adjustGrams = ref(150)
const scanMealType = ref('lunch')
const imgViewMode = ref<'overlay' | 'raw'>('overlay')
const camOpen = ref(false)
const foodVideoRef = ref<HTMLVideoElement>()
let foodStream: MediaStream | null = null

const macroChartRef = ref<HTMLElement>()
let macroChart: echarts.ECharts | null = null

const mealMap: Record<string, string> = {
  breakfast: '早餐',
  lunch: '午餐',
  dinner: '晚餐',
  snack: '加餐'
}

const sourceMap: Record<string, string> = {
  fitbit_replay: 'Fitbit 公开集回放',
  csv_import: '穿戴 CSV 导入',
  manual: '手动补录'
}

const totalDietKcal = computed(() =>
  Math.round(dietList.value.reduce((acc, item) => acc + (item.calories || 0), 0))
)

const macroTotals = computed(() => {
  const p = dietList.value.reduce((a, b) => a + (b.protein_g || 0), 0)
  const c = dietList.value.reduce((a, b) => a + (b.carbs_g || 0), 0)
  const f = dietList.value.reduce((a, b) => a + (b.fat_g || 0), 0)
  return { p: Math.round(p * 10) / 10, c: Math.round(c * 10) / 10, f: Math.round(f * 10) / 10 }
})

const targetProteinG = computed(() => Math.round((profileForm.value.weight_kg || 68) * 1.6))

const liveEstNutrition = computed(() => {
  if (!selectedCand.value) return { calories: 0, protein_g: 0, carbs_g: 0, fat_g: 0 }
  const r = adjustGrams.value / 100.0
  return {
    calories: Math.round(selectedCand.value.kcal_per_100g * r * 10) / 10,
    protein_g: Math.round(selectedCand.value.protein * r * 10) / 10,
    carbs_g: Math.round(selectedCand.value.carbs * r * 10) / 10,
    fat_g: Math.round(selectedCand.value.fat * r * 10) / 10
  }
})

const renderMacroChart = () => {
  if (!macroChartRef.value) return
  macroChart?.dispose()
  macroChart = echarts.init(macroChartRef.value)
  const pKcal = Math.round(macroTotals.value.p * 4)
  const cKcal = Math.round(macroTotals.value.c * 4)
  const fKcal = Math.round(macroTotals.value.f * 9)
  macroChart.setOption({
    tooltip: { trigger: 'item', formatter: '{b}: {c} kcal ({d}%)' },
    series: [
      {
        type: 'pie',
        radius: ['52%', '80%'],
        avoidLabelOverlap: true,
        label: { show: false },
        data: [
          { value: pKcal || 1, name: '蛋白质', itemStyle: { color: '#10b981' } },
          { value: cKcal || 1, name: '碳水化合物', itemStyle: { color: '#38bdf8' } },
          { value: fKcal || 1, name: '脂肪', itemStyle: { color: '#f59e0b' } }
        ]
      }
    ]
  })
}

const loadAll = async () => {
  loading.value = true
  try {
    const [prof, foodRes, dietRes, metricsRes, statusRes]: any = await Promise.all([
      api.getProfile(),
      api.searchFoods(),
      api.listDiet(selectedDietDate.value),
      api.listDailyMetrics(28),
      api.getFoodEngineStatus()
    ])
    profileForm.value = {
      gender: prof.gender,
      age: prof.age,
      height_cm: prof.height_cm,
      weight_kg: prof.weight_kg,
      resting_hr: prof.resting_hr,
      activity_level: prof.activity_level,
      target_goal: prof.target_goal
    }
    bodyMetrics.value = prof.body_metrics
    foods.value = foodRes
    dietList.value = dietRes
    dailyMetrics.value = metricsRes
    foodEngineStatus.value = statusRes
    await nextTick()
    renderMacroChart()
  } finally {
    loading.value = false
  }
}

const recognizeFile = async (file: File | Blob, filename = 'food.jpg') => {
  foodRecognizing.value = true
  try {
    const fd = new FormData()
    fd.append('file', file, filename)
    const res: any = await api.recognizeFoodImage(fd)
    foodResult.value = res
    selectedCand.value = res.top1
    adjustGrams.value = res.portion.suggested_grams
    imgViewMode.value = 'overlay'
    ElMessage.success(`识别完成（${res.latency_ms} ms）：${res.top1.name}（建议 ${res.portion.suggested_grams}g）`)
  } finally {
    foodRecognizing.value = false
  }
}

const handleFoodImagePick = async (uploadFile: any) => {
  if (!uploadFile.raw) return
  await recognizeFile(uploadFile.raw, uploadFile.raw.name || 'food.jpg')
}

const selectCandidate = (cand: any) => {
  selectedCand.value = cand
  const scale = foodResult.value?.portion?.portion_scale || 1.0
  adjustGrams.value = Math.max(20, Math.round((cand.default_serving_g * scale) / 5) * 5)
}

const onDietDateChange = async () => {
  dietList.value = (await api.listDiet(selectedDietDate.value)) as any
  await nextTick()
  renderMacroChart()
}

const logRecognizedFood = async () => {
  if (!selectedCand.value) return
  await api.addDiet({
    record_date: selectedDietDate.value,
    meal_type: scanMealType.value,
    food_name: selectedCand.value.name,
    grams: adjustGrams.value
  })
  dietList.value = (await api.listDiet(selectedDietDate.value)) as any
  dailyMetrics.value = (await api.listDailyMetrics(28)) as any
  await nextTick()
  renderMacroChart()
  ElMessage.success(`已记入(${selectedDietDate.value})：${selectedCand.value.name} ${adjustGrams.value}g（${liveEstNutrition.value.calories} kcal）`)
}

const openFoodCamera = async () => {
  try {
    foodStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: 'environment', width: 640, height: 480 },
      audio: false
    })
    camOpen.value = true
    await nextTick()
    if (foodVideoRef.value) {
      foodVideoRef.value.srcObject = foodStream
    }
  } catch (err: any) {
    ElMessage.error(`无法打开摄像头：${err?.message || '请检查权限'}`)
  }
}

const snapFoodCamera = () => {
  const v = foodVideoRef.value
  if (!v || v.videoWidth === 0) return
  const canvas = document.createElement('canvas')
  canvas.width = v.videoWidth
  canvas.height = v.videoHeight
  canvas.getContext('2d')?.drawImage(v, 0, 0)
  canvas.toBlob(async (blob) => {
    if (blob) {
      closeFoodCamera()
      await recognizeFile(blob, 'camera_food.jpg')
    }
  }, 'image/jpeg', 0.9)
}

const closeFoodCamera = () => {
  camOpen.value = false
  if (foodStream) {
    foodStream.getTracks().forEach((t) => t.stop())
    foodStream = null
  }
}

const saveProfile = async () => {
  const res: any = await api.updateProfile(profileForm.value)
  bodyMetrics.value = res.body_metrics
  ElMessage.success('个人生理基线已更新，代谢参数已重新核算')
}

const addDiet = async () => {
  if (!dietForm.value.food_name) return
  await api.addDiet({ ...dietForm.value, record_date: selectedDietDate.value })
  dietList.value = (await api.listDiet(selectedDietDate.value)) as any
  dailyMetrics.value = (await api.listDailyMetrics(28)) as any
  await nextTick()
  renderMacroChart()
  ElMessage.success('饮食记录已添加并同步热量统计')
}

const delDiet = async (id: number) => {
  await api.deleteDiet(id)
  dietList.value = (await api.listDiet(selectedDietDate.value)) as any
  dailyMetrics.value = (await api.listDailyMetrics(28)) as any
  await nextTick()
  renderMacroChart()
}

const importCsv = async (uploadFile: any) => {
  if (!uploadFile.raw) return
  const fd = new FormData()
  fd.append('file', uploadFile.raw)
  const res: any = await api.importWearableCsv(fd)
  ElMessage.success(`成功导入 ${res.imported_rows} 天穿戴健康数据`)
  dailyMetrics.value = (await api.listDailyMetrics(28)) as any
}

const replayFitbit = async () => {
  loading.value = true
  try {
    await api.replayFitbitDemo()
    dailyMetrics.value = (await api.listDailyMetrics(28)) as any
    ElMessage.success('已回放 28 天公开穿戴健康数据并刷新异常预警模型')
  } finally {
    loading.value = false
  }
}

onMounted(loadAll)
onBeforeUnmount(() => {
  closeFoodCamera()
  macroChart?.dispose()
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

.action-btns,
.vision-btns {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.food-vision-card {
  margin-bottom: 20px;
  border: 1.5px solid #bae6fd;
  background: linear-gradient(180deg, #f0f9ff 0%, #ffffff 34%);
}

.cam-preview-wrap {
  background: #0f172a;
  border-radius: 12px;
  overflow: hidden;
  max-width: 520px;
  margin-bottom: 14px;
}

.food-cam-video {
  width: 100%;
  display: block;
}

.food-result-grid {
  display: grid;
  grid-template-columns: 1fr 1.25fr;
  gap: 18px;
}

.img-tabs {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  flex-wrap: wrap;
  gap: 8px;
}

.roi-badge {
  font-size: 12px;
  color: #0369a1;
  background: #e0f2fe;
  padding: 3px 9px;
  border-radius: 999px;
}

.food-preview-img {
  width: 100%;
  max-height: 295px;
  object-fit: contain;
  background: #0f172a;
  border-radius: 10px;
  display: block;
}

.top5-title {
  font-size: 13px;
  font-weight: 600;
  color: #334155;
  margin-bottom: 8px;
}

.cand-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-bottom: 14px;
}

.cand-row {
  padding: 7px 10px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  cursor: pointer;
  background: #ffffff;
  transition: all 0.15s;
}

.cand-row.active {
  border-color: #10b981;
  background: #ecfdf5;
}

.cand-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
  font-size: 13px;
}

.cand-name {
  font-weight: 700;
  color: #0f172a;
}

.cand-meta {
  font-size: 11px;
  color: #64748b;
  margin-left: auto;
}

.cand-conf {
  font-size: 12px;
  color: #0369a1;
  min-width: 44px;
  text-align: right;
}

.portion-adjust {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 12px 14px;
}

.adjust-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 13px;
  margin-bottom: 6px;
}

.est-kcal {
  font-size: 20px;
  color: #10b981;
}

.macro-mini-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 8px;
}

.m-chip {
  font-size: 12px;
  padding: 3px 8px;
  border-radius: 6px;
  font-weight: 600;
}

.m-chip.p {
  background: #d1fae5;
  color: #065f46;
}
.m-chip.c {
  background: #e0f2fe;
  color: #075985;
}
.m-chip.f {
  background: #fef3c7;
  color: #92400e;
}

.food-empty-tip {
  font-size: 13px;
  color: #64748b;
  background: #f8fafc;
  border: 1px dashed #cbd5e1;
  border-radius: 10px;
  padding: 14px 16px;
}

.top-grid {
  display: grid;
  grid-template-columns: 1fr 1.15fr;
  gap: 18px;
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

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 4px 12px;
}

.meta-box {
  margin-top: 16px;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 10px;
}

.meta-item {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: #64748b;
}

.meta-item strong {
  font-size: 17px;
  color: #0f172a;
}

.c-green {
  color: #10b981;
}

.diet-macro-wrap {
  display: flex;
  align-items: center;
  gap: 16px;
  background: #f8fafc;
  border-radius: 10px;
  padding: 8px 14px;
  margin-bottom: 12px;
}

.macro-chart {
  width: 96px;
  height: 96px;
  flex-shrink: 0;
}

.macro-summary {
  font-size: 13px;
  color: #334155;
  line-height: 1.75;
}

.macro-tip {
  font-size: 11px;
  color: #64748b;
}

.diet-form {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.diet-total {
  font-size: 13px;
  color: #475569;
}

.csv-tip {
  font-size: 12px;
  color: #64748b;
}

@media (max-width: 1100px) {
  .food-result-grid,
  .top-grid {
    grid-template-columns: 1fr;
  }
}
</style>
