<template>
  <router-view v-if="route.meta?.public" />
  <div v-else class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-logo">
          <el-icon :size="22"><DataAnalysis /></el-icon>
        </div>
        <div>
          <div class="brand-title">HealthMotion Lab</div>
          <div class="brand-sub">个人健康管理与运动分析</div>
        </div>
      </div>

      <nav class="nav-list">
        <router-link
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: route.path === item.path }"
        >
          <el-icon :size="18"><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
          <span v-if="item.badge" class="nav-badge">{{ item.badge }}</span>
        </router-link>
      </nav>

      <div class="sidebar-footer">
        <div class="engine-pill">
          <span class="dot"></span>
          <span>三引擎：姿态 · 识食 · 生理</span>
        </div>
        <div class="tech-note">纯本地推理 · 零黑盒大模型套壳</div>
      </div>
    </aside>

    <div class="main-wrap">
      <header class="topbar">
        <div class="topbar-left">
          <span class="crumb-title">{{ currentTitle }}</span>
          <el-tag size="small" type="success" effect="plain" round class="arch-tag">B/S 跨端 Web 架构</el-tag>
        </div>
        <div class="topbar-right">
          <div class="user-chip" v-if="profile">
            <span class="avatar">{{ (profile.nickname || '演').slice(0, 1) }}</span>
            <div class="user-meta">
              <div class="u-name">{{ profile.nickname }}</div>
              <div class="u-sub">
                BMI {{ profile.body_metrics?.bmi }} · 静息心率 {{ profile.resting_hr }} bpm
              </div>
            </div>
          </div>
          <el-button size="small" plain class="no-print" @click="goSwitchAccount">
            切换账号
          </el-button>
        </div>
      </header>

      <main class="content-area">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from './api'

const route = useRoute()
const router = useRouter()
const profile = ref<any>(null)

const navItems = [
  { path: '/dashboard', label: '综合健康驾驶舱', icon: 'Odometer' },
  { path: '/pose', label: '视觉姿态分析', icon: 'VideoCamera', badge: '5类' },
  { path: '/track', label: '户外轨迹与训练负荷', icon: 'MapLocation' },
  { path: '/health', label: '拍照识食与健康档案', icon: 'Camera', badge: '新' },
  { path: '/report', label: '风险预警与健康周报', icon: 'Warning' }
]

const currentTitle = computed(() => (route.meta?.title as string) || '个人健康管理与运动分析系统')

const loadProfile = async () => {
  if (route.meta?.public) return
  try {
    profile.value = await api.getProfile()
  } catch {
    // 忽略首次加载错误
  }
}

const goSwitchAccount = () => {
  localStorage.removeItem('hm_token')
  localStorage.removeItem('hm_user')
  router.push('/login')
}

onMounted(loadProfile)
watch(() => route.path, loadProfile)
</script>

<style scoped>
.app-shell {
  display: flex;
  min-height: 100vh;
}

.sidebar {
  width: 256px;
  background: linear-gradient(180deg, #0f172a 0%, #111c34 100%);
  color: #e2e8f0;
  display: flex;
  flex-direction: column;
  padding: 20px 14px;
  flex-shrink: 0;
  position: sticky;
  top: 0;
  height: 100vh;
}

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 6px 8px 20px;
  border-bottom: 1px solid rgba(148, 163, 184, 0.16);
  margin-bottom: 18px;
}

.brand-logo {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: linear-gradient(135deg, #0ea5e9, #10b981);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  flex-shrink: 0;
}

.brand-title {
  font-size: 16px;
  font-weight: 700;
  color: #f8fafc;
}

.brand-sub {
  font-size: 11px;
  color: #94a3b8;
  margin-top: 2px;
}

.nav-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  flex: 1;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 11px 14px;
  border-radius: 10px;
  color: #cbd5e1;
  text-decoration: none;
  font-size: 14px;
  font-weight: 500;
  transition: all 0.18s ease;
  white-space: nowrap;
}

.nav-item:hover {
  background: rgba(148, 163, 184, 0.12);
  color: #ffffff;
}

.nav-item.active {
  background: linear-gradient(90deg, rgba(14, 165, 233, 0.24), rgba(16, 185, 129, 0.16));
  color: #ffffff;
  border: 1px solid rgba(56, 189, 248, 0.35);
}

.nav-badge {
  margin-left: auto;
  font-size: 10px;
  padding: 2px 7px;
  border-radius: 999px;
  background: #10b981;
  color: #052e16;
  font-weight: 700;
  white-space: nowrap;
  flex-shrink: 0;
}

.sidebar-footer {
  margin-top: auto;
  padding: 12px;
  border-radius: 10px;
  background: rgba(15, 23, 42, 0.65);
  border: 1px solid rgba(148, 163, 184, 0.16);
}

.engine-pill {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #a7f3d0;
  font-weight: 600;
}

.dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #10b981;
  box-shadow: 0 0 8px #10b981;
}

.tech-note {
  font-size: 11px;
  color: #94a3b8;
  margin-top: 6px;
}

.main-wrap {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.topbar {
  height: 62px;
  background: #ffffff;
  border-bottom: 1px solid #e2e8f0;
  padding: 0 28px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  position: sticky;
  top: 0;
  z-index: 20;
}

.topbar-left,
.topbar-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.crumb-title {
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
  white-space: nowrap;
}

.user-chip {
  display: flex;
  align-items: center;
  gap: 10px;
}

.avatar {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  background: #e0f2fe;
  color: #0284c7;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
}

.u-name {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  white-space: nowrap;
}

.u-sub {
  font-size: 11px;
  color: #64748b;
  white-space: nowrap;
}

.content-area {
  padding: 24px 28px 36px;
  flex: 1;
}

@media (max-width: 900px) {
  .sidebar {
    width: 62px;
    padding: 16px 6px;
  }
  .brand-title,
  .brand-sub,
  .nav-item span,
  .nav-badge,
  .sidebar-footer,
  .user-meta,
  .arch-tag {
    display: none;
  }
  .topbar {
    padding: 0 12px;
    height: 54px;
  }
  .crumb-title {
    font-size: 14px;
  }
  .content-area {
    padding: 12px;
  }
}

@media (max-width: 520px) {
  .sidebar {
    width: 50px;
    padding: 12px 4px;
  }
  .brand-logo {
    width: 34px;
    height: 34px;
  }
  .nav-item {
    justify-content: center;
    padding: 10px 4px;
  }
  .topbar-left {
    max-width: 55%;
    overflow: hidden;
  }
  .crumb-title {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .avatar {
    display: none;
  }
}
</style>
