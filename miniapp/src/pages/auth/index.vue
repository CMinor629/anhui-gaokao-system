<template>
  <view class="site-auth">
    <SiteHeader current="auth" />
  <view class="page">
    <view class="hero-brand">
      <view class="brand-title">皖志愿</view>
      <view class="brand-sub">安徽 3+1+2 新高考智能填报与规划平台</view>
    </view>

    <view class="panel">
      <view class="mode-tabs">
        <button
          class="mode-tab"
          :class="{ active: mode === 'login' }"
          @tap="mode = 'login'"
        >
          账号登录
        </button>
        <button
          class="mode-tab"
          :class="{ active: mode === 'register' }"
          @tap="mode = 'register'"
        >
          新用户注册
        </button>
      </view>

      <view class="form">
        <view class="sub">用户名 / 手机号</view>
        <input
          class="field"
          v-model="form.username"
          placeholder="请输入用户名（至少 2 位）"
        />

        <view class="sub">登录密码</view>
        <input
          class="field"
          password
          v-model="form.password"
          placeholder="请输入密码（注册至少 6 位）"
        />

        <template v-if="mode === 'register'">
          <view class="sub">考生 / 家长称呼（选填）</view>
          <input
            class="field"
            v-model="form.nickname"
            placeholder="例如：张同学家长"
          />

          <view class="sub">手机号（选填）</view>
          <input
            class="field"
            v-model="form.phone"
            placeholder="用于登录找回"
          />

          <view class="sub">2025 高考成绩（分）</view>
          <input
            class="field"
            type="number"
            v-model="form.score"
            placeholder="0–750 分，如 600"
          />

          <view class="sub">首选科目</view>
          <view class="chips">
            <button
              v-for="s in ['物理', '历史']"
              :key="s"
              class="chip"
              :class="{ on: form.first_subject === s }"
              @tap="form.first_subject = s"
            >
              {{ s }}
            </button>
          </view>

          <view class="sub" style="margin-top: 8px">再选科目（选 2 门）</view>
          <view class="chips">
            <button
              v-for="s in electives"
              :key="s"
              class="chip"
              :class="{ on: form.reselect_subjects.includes(s) }"
              @tap="toggleElective(s)"
            >
              {{ s }}
            </button>
          </view>
        </template>

        <button class="primary full" style="margin-top: 16px" @tap="submit">
          {{ mode === 'login' ? '立即登录' : '注册并进入工作台' }}
        </button>
      </view>
    </view>

    <view class="panel">
      <view class="between">
        <view>
          <view class="section" style="margin: 0">免注册快速体验</view>
          <view class="sub">体验账号使用共享档案，请勿填写个人信息</view>
        </view>
        <button class="btn on" @tap="quickDemo">一键体验</button>
      </view>
    </view>
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref, reactive } from 'vue'
import { request, notice } from '../../utils/request'
import {
  state, goPlan, activeProfile,
  setSession,
  demoLogin,
  refreshPlans,
  refreshFavorites,
  goHome
} from '../../utils/store'

const electives = ['化学', '生物', '思想政治', '地理']
const mode = ref('login')
const form = reactive({
  username: '',
  password: '',
  nickname: '',
  phone: '',
  score: String(activeProfile().score),
  first_subject: activeProfile().first_subject,
  reselect_subjects: [...activeProfile().reselect_subjects]
})

function toggleElective(s) {
  const arr = form.reselect_subjects
  if (arr.includes(s)) {
    form.reselect_subjects = arr.filter((x) => x !== s)
  } else if (arr.length < 2) {
    arr.push(s)
  } else {
    notice('请先取消一门再选科目')
  }
}

async function submit() {
  if (!form.username.trim() || !form.password) {
    return notice('请输入账号和密码')
  }
  let auth
  if (mode.value === 'login') {
    auth = await request('/auth/login', 'POST', {
      username: form.username.trim(),
      password: form.password
    }, '正在登录')
  } else {
    if (form.password.length < 6) return notice('密码至少 6 位')
    if (form.reselect_subjects.length !== 2) return notice('请选择 2 门再选科目')
    const score = Number(form.score)
    if (!/^\d+$/.test(String(form.score)) || score < 0 || score > 750) {
      return notice('请输入 0–750 之间的整数分数')
    }
    auth = await request('/auth/register', 'POST', {
      username: form.username.trim(),
      password: form.password,
      nickname: form.nickname.trim(),
      phone: form.phone.trim() || null,
      score,
      first_subject: form.first_subject,
      reselect_subjects: form.reselect_subjects
    }, '正在注册')
  }
  setSession(auth)
  await Promise.all([refreshPlans(), refreshFavorites()])
  notice(mode.value === 'login' ? '登录成功' : '注册成功')
  if (state.planAction) goPlan()
  else goHome()
}

async function quickDemo() {
  await demoLogin()
  notice('已进入演示体验账号')
  if (state.planAction) goPlan()
  else goHome()
}
</script>
<style scoped>
.hero-brand {
  text-align: center;
  padding: 20px 8px 16px;
}
.brand-title {
  font-size: 28px;
  font-weight: 800;
  color: #16448c;
  letter-spacing: 2px;
}
.brand-sub {
  font-size: 13px;
  color: #475569;
  margin-top: 4px;
}
.mode-tabs {
  display: flex;
  border-bottom: 1px solid #e5eaf1;
  margin-bottom: 14px;
}
.mode-tab {
  flex: 1;
  background: transparent;
  border: 0;
  border-radius: 0;
  color: #475569;
  font-size: 15px;
  line-height: 38px;
}
.mode-tab:after {
  border: none;
}
.mode-tab.active {
  color: #2563eb;
  font-weight: 700;
  border-bottom: 2px solid #2563eb;
}
.full {
  width: 100%;
}
</style>
