<template>
  <view class="site-mine">
    <SiteHeader current="mine" />
  <view class="page">
    <view v-if="!state.user" class="panel empty">
      <view class="title" style="margin-bottom: 6px">欢迎使用皖志愿</view>
      <view class="sub">登录或注册账号，保存你的高考成绩、选科、避坑偏好与志愿方案</view>
      <view class="actions" style="justify-content: center; margin-top: 14px">
        <button class="primary" @tap="goAuth">登录 / 注册</button>
        <button class="btn" @tap="tryDemo">一键体验</button>
      </view>
    </view>

    <template v-else>
      <!-- 用户头部卡片 -->
      <view class="panel account-card">
        <view class="between">
          <view>
            <view class="title">{{ state.user.nickname || state.user.username }}</view>
            <view class="sub">
              账号：{{ state.user.username }} · {{ state.user.first_subject }} / {{ state.user.reselect_subjects.join('·') }}
            </view>
          </view>
          <button class="small danger" @tap="logout">退出登录</button>
        </view>
        <view class="facts">
          <view class="fact">
            <view class="number">{{ state.user.score }}</view>
            <text class="sub">高考分数</text>
          </view>
          <view class="fact">
            <view class="number">{{ fmt(state.user.rank) }}</view>
            <text class="sub">省位次</text>
          </view>
          <view class="fact">
            <view class="number">{{ state.favorites.length }}</view>
            <text class="sub">备选收藏</text>
          </view>
        </view>
      </view>

      <!-- 常用工具入口 -->
      <view class="panel">
        <view class="between menu-row" @tap="goFavorites">
          <text>我的备选收藏夹</text>
          <text class="sub">{{ state.favorites.length }} 个专业组 ›</text>
        </view>
        <view class="between menu-row sep" @tap="goCompare">
          <text>已勾选院校对比</text>
          <text class="sub">{{ state.compare.length }} / 3 ›</text>
        </view>
        <view class="between menu-row sep" @tap="goScoreRank">
          <text>一分一段与位次模拟</text>
          <text class="sub">查看涨跌分影响 ›</text>
        </view>
      </view>

      <!-- 考生档案与避坑偏好表单 -->
      <view class="panel">
        <view class="title" style="margin-bottom: 10px">考生档案与避坑设置</view>

        <view class="sub">称呼 / 昵称</view>
        <input class="field" v-model="draft.nickname" placeholder="如：张同学家长" />

        <view class="sub">2025 高考总分（0–750）</view>
        <input class="field" type="number" v-model="draft.score" />

        <view class="sub">首选科目</view>
        <view class="chips" style="margin: 6px 0 10px">
          <button
            v-for="s in ['物理', '历史']"
            :key="s"
            class="chip"
            :class="{ on: draft.first_subject === s }"
            @tap="draft.first_subject = s"
          >
            {{ s }}
          </button>
        </view>

        <view class="sub">再选科目（选 2 门）</view>
        <view class="chips" style="margin: 6px 0 10px">
          <button
            v-for="s in electives"
            :key="s"
            class="chip"
            :class="{ on: draft.reselect_subjects.includes(s) }"
            @tap="toggleElective(s)"
          >
            {{ s }}
          </button>
        </view>

        <view class="sub">意向区域</view>
        <view class="chips" style="margin: 6px 0 10px">
          <button
            v-for="r in ['', '安徽省内', '长三角']"
            :key="r"
            class="chip"
            :class="{ on: draft.preferred_region === r }"
            @tap="draft.preferred_region = r"
          >
            {{ r || '全国不限' }}
          </button>
        </view>

        <view class="sub">年学费上限（元/年，留空表示不限）</view>
        <view class="chips" style="margin: 6px 0">
          <button
            v-for="b in [null, 8000, 15000, 30000]"
            :key="String(b)"
            class="chip"
            :class="{ on: draft.budget_max === b }"
            @tap="draft.budget_max = b"
          >
            {{ b ? '≤ ' + b : '不限' }}
          </button>
        </view>

        <view class="sub" style="margin-top: 8px">体检受限项（体检会自动标红冲突专业组）</view>
        <view class="chips" style="margin: 6px 0 12px">
          <button
            v-for="h in ['色盲色弱受限']"
            :key="h"
            class="chip"
            :class="{ on: draft.health_limits.includes(h) }"
            @tap="toggleHealth(h)"
          >
            {{ draft.health_limits.includes(h) ? '✓ ' : '' }}{{ h }}
          </button>
        </view>

        <button class="primary" style="width: 100%" @tap="saveProfile">
          保存档案并重算位次
        </button>
      </view>
    </template>
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { reactive } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { request, notice } from '../../utils/request'
import {
  state,
  loadSession,
  demoLogin,
  clearSession,
  refreshPlans,
  refreshFavorites,
  fmt,
  goAuth,
  goFavorites,
  goCompare,
  goScoreRank
} from '../../utils/store'

const electives = ['化学', '生物', '思想政治', '地理']
const draft = reactive({
  nickname: '',
  score: '600',
  first_subject: '物理',
  reselect_subjects: ['化学', '生物'],
  preferred_region: '',
  budget_max: null,
  health_limits: []
})

function syncDraft(u) {
  if (!u) return
  draft.nickname = u.nickname || ''
  draft.score = String(u.score)
  draft.first_subject = u.first_subject
  draft.reselect_subjects = [...(u.reselect_subjects || [])]
  draft.preferred_region = u.preferred_region || ''
  draft.budget_max = u.budget_max ?? null
  draft.health_limits = [...(u.health_limits || [])]
}

function toggleElective(s) {
  if (draft.reselect_subjects.includes(s)) {
    draft.reselect_subjects = draft.reselect_subjects.filter((x) => x !== s)
  } else if (draft.reselect_subjects.length < 2) {
    draft.reselect_subjects.push(s)
  } else {
    notice('请先取消一门再选科目')
  }
}

function toggleHealth(h) {
  if (draft.health_limits.includes(h)) {
    draft.health_limits = draft.health_limits.filter((x) => x !== h)
  } else {
    draft.health_limits.push(h)
  }
}

async function saveProfile() {
  const score = Number(draft.score)
  if (
    draft.reselect_subjects.length !== 2 ||
    !/^\d+$/.test(String(draft.score)) ||
    score < 0 ||
    score > 750
  ) {
    return notice('请输入 0–750 分并选择 2 门再选科目')
  }
  state.user = await request(
    '/auth/me/profile',
    'POST',
    {
      nickname: draft.nickname.trim(),
      year: state.user.year,
      foreign_language: state.user.foreign_language,
      single_subject_scores: state.user.single_subject_scores,
      score,
      first_subject: draft.first_subject,
      reselect_subjects: draft.reselect_subjects,
      preferred_region: draft.preferred_region,
      budget_max: draft.budget_max,
      health_limits: draft.health_limits
    },
    '正在保存'
  )
  await refreshPlans()
  notice('档案已更新，位次与方案梯度已重算')
}

async function tryDemo() {
  const u = await demoLogin()
  syncDraft(u)
}

function logout() {
  clearSession()
  notice('已退出登录')
}

onShow(async () => {
  const u = await loadSession()
  if (u) {
    syncDraft(u)
    await Promise.all([refreshPlans(), refreshFavorites()])
  }
})
</script>
<style scoped>
.menu-row {
  padding: 4px 0;
}
</style>
