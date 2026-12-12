<template>
  <view class="site-head" :class="{ 'home-head': current === 'index' }">
    <view class="nav-inner">
      <button class="plain logo" @tap="goHome">
        <image src="/static/nav/brand.png" />
        皖志愿
      </button>
      <view class="location">
        <image src="/static/nav/location.png" />
        安徽
      </view>
      <view class="nav-links">
        <button
          v-for="item in links"
          :key="item.key"
          class="plain nav-item"
          :class="{ active: current === item.key }"
          @tap="navigate(item)"
        >
          {{ item.name }}
        </button>
      </view>
      <button class="plain account" @tap="account">
        {{
          state.user
            ? state.user.nickname || state.user.username
            : '登录 / 注册'
        }}
      </button>
    </view>
    <view v-if="nested" class="crumb">
      <button class="plain return" @tap="back">‹ 返回上页</button>
      <text>{{ nested }}</text>
    </view>
  </view>
</template>

<script setup>
import {
  state,
  goHome,
  goMajors,
  goSchools,
  goScoreRank,
  goAssistant,
  goPlan,
  goMine,
  goAuth
} from '../utils/store'

import { sections, batchUrl } from '../utils/batches'

const props = defineProps({ current: String })
const nested = {
  'major-schools': '按专业选校',
  detail: '院校专业组详情',
  favorites: '我的收藏',
  compare: '院校对比'
}[props.current]
function back() {
  if (getCurrentPages().length > 1) uni.navigateBack()
  else goHome()
}
const links = [
  { name: '首页', key: 'index', action: goHome },
  ...sections.map((section) => ({
    name: section.label,
    key: section.key,
    action: () => {
      const url = batchUrl(section.batches[0])
      if (sections.some((s) => s.key === props.current)) uni.redirectTo({ url })
      else uni.navigateTo({ url })
    }
  })),
  { name: '查大学', key: 'schools', action: goSchools },
  { name: '查专业', key: 'majors', action: goMajors },
  { name: '一分一段', key: 'score-rank', action: goScoreRank },
  { name: '志愿表', key: 'plan', action: goPlan },
  { name: 'AI 助手', key: 'assistant', action: goAssistant }
]
function navigate(item) {
  if (props.current !== item.key) item.action()
}
function account() {
  if (props.current === 'auth' && !state.user) return
  if (state.user) goMine()
  else goAuth()
}
</script>

<style scoped>
.site-head {
  display: none;
}
.plain {
  padding: 0;
  margin: 0;
  background: transparent;
  border: none;
  border-radius: 0;
  line-height: 1.4;
  display: flex;
  align-items: center;
  color: #172e4b;
  font-size: 16px;
}
.plain:after {
  border: none;
}
.site-head.home-head {
  display: block;
  background: #fff;
}
.nav-inner {
  max-width: 1180px;
  margin: auto;
  display: flex;
  align-items: center;
  height: 62px;
  width: 92%;
  gap: 15px;
}
.logo {
  font-size: 23px;
  font-weight: 850;
  letter-spacing: 1px;
  color: #1452c4;
  gap: 7px;
}
.logo image {
  width: 32px;
  height: 32px;
}
.location {
  display: flex;
  align-items: center;
  font-size: 14px;
  gap: 4px;
  color: #485e79;
}
.location image {
  width: 17px;
  height: 17px;
}
.nav-links {
  display: none;
}
.account {
  font-size: 14px;
  padding: 8px 16px;
  border-radius: 8px;
  color: white;
  background: #205ee5;
  margin-left: auto;
  font-weight: 600;
  max-width: 140px;
  white-space: nowrap;
  overflow: hidden;
}
@media (min-width: 980px) {
  .site-head,
  .site-head.home-head {
    display: block;
    width: 100%;
    background: white;
    box-shadow: 0 1px 0 #182d4910;
    position: relative;
    z-index: 8;
  }
  .crumb {
    width: 92%;
    max-width: 1180px;
    margin: auto;
    display: flex;
    align-items: center;
    gap: 18px;
    border-top: 1px solid #edf2fa;
    padding: 10px 0;
    color: #607895;
  }
  .return {
    font-size: 14px;
    color: #1654cc;
  }
  .nav-inner {
    height: 76px;
    gap: 22px;
  }
  .nav-links {
    align-self: stretch;
    display: flex;
    flex: 1;
    justify-content: space-evenly;
  }
  .nav-item {
    position: relative;
    font-size: 16px;
    white-space: nowrap;
  }
  .nav-item.active,
  .nav-item:hover {
    color: #175bed;
    font-weight: 600;
  }
  .nav-item.active:before {
    content: '';
    position: absolute;
    bottom: 0;
    left: 10%;
    width: 80%;
    height: 3px;
    background: #2563eb;
    border-radius: 3px;
  }
  .account {
    padding: 10px 21px;
    font-size: 15px;
  }
  .logo {
    font-size: 26px;
  }
  .logo image {
    width: 38px;
    height: 38px;
  }
}
</style>
