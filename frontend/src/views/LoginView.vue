<template>
  <div class="login-page">
    <div class="login-left">
      <div class="hero-brand">
        <div class="hero-logo">
          <el-icon :size="28"><DataAnalysis /></el-icon>
        </div>
        <div>
          <h1>HealthMotion Lab</h1>
          <p>个人健康管理与运动分析系统</p>
        </div>
      </div>

      <h2 class="hero-headline">
        无需专用穿戴硬件<br />
        本地双引擎视觉 · 生理建模闭环
      </h2>

      <div class="feature-list">
        <div class="feat-item">
          <el-icon class="f-icon"><VideoCamera /></el-icon>
          <div>
            <strong>YOLOv8n-Pose 视觉姿态分析</strong>
            <p>支持 5 类动作 + 随机森林自动分类、One-Euro 防抖与红框回溯抓拍</p>
          </div>
        </div>
        <div class="feat-item">
          <el-icon class="f-icon"><Camera /></el-icon>
          <div>
            <strong>本地拍照食物热量识别</strong>
            <p>Chinese-CLIP ONNX 检索 76 种中餐/健身菜品 + OpenCV 份量估算</p>
          </div>
        </div>
        <div class="feat-item">
          <el-icon class="f-icon"><MapLocation /></el-icon>
          <div>
            <strong>运动生理建模与异常预警</strong>
            <p>GPX 抽稀、Banister TRIMP/ATL/CTL/TSB、有氧解耦与孤立森林基线预警</p>
          </div>
        </div>
      </div>
    </div>

    <div class="login-right">
      <div class="auth-card">
        <el-tabs v-model="tab" stretch>
          <el-tab-pane label="账号登录" name="login" />
          <el-tab-pane label="注册新用户" name="register" />
        </el-tabs>

        <el-form v-if="tab === 'login'" :model="loginForm" label-position="top" @submit.prevent="doLogin">
          <el-form-item label="用户名">
            <el-input v-model="loginForm.username" placeholder="请输入用户名（演示：demo）" size="large" />
          </el-form-item>
          <el-form-item label="密码">
            <el-input
              v-model="loginForm.password"
              type="password"
              show-password
              placeholder="请输入密码（演示：demo123）"
              size="large"
              @keyup.enter="doLogin"
            />
          </el-form-item>
          <el-button type="primary" size="large" :loading="submitting" style="width: 100%; margin-top: 8px" @click="doLogin">
            登录系统
          </el-button>
          <el-button size="large" plain style="width: 100%; margin: 12px 0 0 0" @click="quickDemoLogin">
            一键使用演示账号进入（demo / demo123）
          </el-button>
        </el-form>

        <el-form v-else :model="regForm" label-position="top" @submit.prevent="doRegister">
          <el-form-item label="用户名">
            <el-input v-model="regForm.username" placeholder="字母或数字，例如 student01" size="large" />
          </el-form-item>
          <el-form-item label="昵称">
            <el-input v-model="regForm.nickname" placeholder="例如：李同学" size="large" />
          </el-form-item>
          <el-form-item label="密码">
            <el-input v-model="regForm.password" type="password" show-password placeholder="至少 6 位" size="large" />
          </el-form-item>
          <el-button type="success" size="large" :loading="submitting" style="width: 100%; margin-top: 8px" @click="doRegister">
            注册并进入系统
          </el-button>
        </el-form>

        <div class="auth-tip">
          多用户数据严格通过 JWT Token 隔离，新注册账号拥有独立健康档案与运动记录。
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const router = useRouter()
const tab = ref<'login' | 'register'>('login')
const submitting = ref(false)
const loginForm = ref({ username: '', password: '' })
const regForm = ref({ username: '', nickname: '', password: '' })

const persistAndEnter = (res: any) => {
  localStorage.setItem('hm_token', res.access_token)
  localStorage.setItem('hm_user', JSON.stringify(res.user))
  ElMessage.success(`欢迎回来，${res.user.nickname}`)
  router.push('/dashboard')
}

const doLogin = async () => {
  if (!loginForm.value.username || !loginForm.value.password) {
    ElMessage.warning('请输入用户名和密码')
    return
  }
  submitting.value = true
  try {
    const res = await api.login(loginForm.value)
    persistAndEnter(res)
  } finally {
    submitting.value = false
  }
}

const quickDemoLogin = async () => {
  loginForm.value = { username: 'demo', password: 'demo123' }
  await doLogin()
}

const doRegister = async () => {
  if (!regForm.value.username || regForm.value.password.length < 4) {
    ElMessage.warning('请输入有效用户名与密码（至少 4 位）')
    return
  }
  submitting.value = true
  try {
    const res = await api.register({
      username: regForm.value.username,
      password: regForm.value.password,
      nickname: regForm.value.nickname || regForm.value.username
    })
    persistAndEnter(res)
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 1.15fr 1fr;
  background: #0f172a;
}

.login-left {
  padding: 56px 64px;
  background: radial-gradient(circle at top left, rgba(14, 165, 233, 0.22), transparent 55%),
    linear-gradient(160deg, #0f172a 0%, #111c34 100%);
  color: #f8fafc;
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.hero-brand {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-bottom: 34px;
}

.hero-logo {
  width: 52px;
  height: 52px;
  border-radius: 14px;
  background: linear-gradient(135deg, #0ea5e9, #10b981);
  display: flex;
  align-items: center;
  justify-content: center;
}

.hero-brand h1 {
  margin: 0;
  font-size: 24px;
}

.hero-brand p {
  margin: 3px 0 0;
  color: #94a3b8;
  font-size: 13px;
}

.hero-headline {
  font-size: 32px;
  line-height: 1.35;
  margin: 0 0 36px;
  font-weight: 700;
}

.feature-list {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.feat-item {
  display: flex;
  gap: 14px;
  align-items: flex-start;
}

.f-icon {
  font-size: 22px;
  color: #38bdf8;
  margin-top: 2px;
  flex-shrink: 0;
}

.feat-item strong {
  font-size: 15px;
  display: block;
}

.feat-item p {
  margin: 3px 0 0;
  font-size: 13px;
  color: #94a3b8;
}

.login-right {
  background: #f1f5f9;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 36px;
}

.auth-card {
  width: 100%;
  max-width: 420px;
  background: #ffffff;
  border-radius: 18px;
  padding: 30px 32px;
  border: 1px solid #e2e8f0;
  box-shadow: 0 18px 42px rgba(15, 23, 42, 0.08);
}

.auth-tip {
  margin-top: 20px;
  font-size: 12px;
  color: #64748b;
  text-align: center;
  line-height: 1.5;
}

@media (max-width: 900px) {
  .login-page {
    grid-template-columns: 1fr;
  }
  .login-left {
    padding: 32px 24px;
  }
  .hero-headline {
    font-size: 24px;
    margin-bottom: 20px;
  }
}
</style>
