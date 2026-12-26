import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/dashboard' },
    {
      path: '/login',
      name: 'Login',
      component: () => import('../views/LoginView.vue'),
      meta: { title: '登录 / 注册', public: true }
    },
    {
      path: '/dashboard',
      name: 'Dashboard',
      component: () => import('../views/DashboardView.vue'),
      meta: { title: '综合健康驾驶舱' }
    },
    {
      path: '/pose',
      name: 'PoseAnalysis',
      component: () => import('../views/PoseAnalysisView.vue'),
      meta: { title: '视觉运动姿态分析' }
    },
    {
      path: '/track',
      name: 'TrackLoad',
      component: () => import('../views/TrackLoadView.vue'),
      meta: { title: '户外轨迹与训练负荷' }
    },
    {
      path: '/health',
      name: 'HealthLog',
      component: () => import('../views/HealthLogView.vue'),
      meta: { title: '拍照识食与健康档案' }
    },
    {
      path: '/report',
      name: 'ReportAlert',
      component: () => import('../views/ReportAlertView.vue'),
      meta: { title: '风险预警与健康周报' }
    }
  ]
})

export default router
