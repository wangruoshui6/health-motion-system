import request from './request'

export const api = {
  // 认证与生理基线
  login: (data: { username: string; password: string }) => request.post('/api/auth/login', data),
  register: (data: { username: string; password: string; nickname: string }) =>
    request.post('/api/auth/register', data),
  getProfile: () => request.get('/api/auth/profile'),
  updateProfile: (data: Record<string, any>) => request.put('/api/auth/profile', data),

  // 驾驶舱与周报
  getOverview: () => request.get('/api/dashboard/overview'),
  getWeeklyReport: () => request.get('/api/dashboard/weekly-report'),

  // 视觉运动姿态分析
  getPoseEngineStatus: () => request.get('/api/pose/engine-status'),
  analyzeDemoPose: (exercise_type: string) =>
    request.post('/api/pose/analyze-demo', { exercise_type }),
  analyzeUploadedVideo: (formData: FormData) =>
    request.post('/api/pose/analyze-video', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    }),
  listPoseSessions: () => request.get('/api/pose/sessions'),
  getPoseSession: (id: number) => request.get(`/api/pose/sessions/${id}`),
  deletePoseSession: (id: number) => request.delete(`/api/pose/sessions/${id}`),

  // 拍照食物热量识别（本地 Chinese-CLIP ONNX + OpenCV 份量分割）
  getFoodEngineStatus: () => request.get('/api/food/engine-status'),
  recognizeFoodImage: (formData: FormData) =>
    request.post('/api/food/recognize', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    }),

  // 户外轨迹与训练负荷
  importGpx: (formData: FormData) =>
    request.post('/api/track/import-gpx', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    }),
  importSampleTrack: () => request.post('/api/track/import-sample'),
  listTracks: () => request.get('/api/track/sessions'),
  getTrackDetail: (id: number) => request.get(`/api/track/sessions/${id}`),
  getTrainingLoad: () => request.get('/api/track/training-load'),

  // 健康日志、穿戴数据与饮食
  listDailyMetrics: (days = 28) => request.get('/api/health/metrics', { params: { days } }),
  saveDailyMetric: (data: Record<string, any>) => request.post('/api/health/metrics', data),
  importWearableCsv: (formData: FormData) =>
    request.post('/api/health/import-csv', formData, {
      headers: { 'Content-Type': 'multipart/form-data' }
    }),
  replayFitbitDemo: () => request.post('/api/health/replay-demo'),
  searchFoods: (keyword = '') => request.get('/api/health/foods', { params: { keyword } }),
  listDiet: (record_date?: string) =>
    request.get('/api/health/diet', { params: record_date ? { record_date } : {} }),
  addDiet: (data: Record<string, any>) => request.post('/api/health/diet', data),
  deleteDiet: (id: number) => request.delete(`/api/health/diet/${id}`),

  // 风险预警
  listAlerts: () => request.get('/api/alerts'),
  runAnomalyDetect: () => request.post('/api/alerts/detect'),
  toggleResolveAlert: (id: number) => request.patch(`/api/alerts/${id}/resolve`)
}
