<template>
  <view class="site-favorites">
    <SiteHeader current="favorites" />
  <view class="page">
    <view class="between">
      <text class="title">我的备选收藏夹</text>
      <text class="sub">共 {{ items.length }} 个专业组</text>
    </view>

    <view v-for="g in items" :key="g.id" class="card" style="margin-top: 10px">
      <view @tap="detail(g.id)">
        <view class="between">
          <text class="school">{{ g.school_name }} · {{ g.group_code }}组</text>
          <text class="sub">{{ g.province }} · {{ g.city }}</text>
        </view>
        <view class="sub" style="margin: 4px 0">
          {{ g.school_tags_json.join(' · ') }}　选科：{{ g.first_subject }}/{{ g.reselect_req }}
        </view>
        <view class="sub">
          2025 最低 {{ g.min_score }} 分 / {{ fmt(g.min_rank) }} 名 · 计划 {{ g.plan_count }} 人
        </view>
        <view style="margin-top: 4px">{{ g.majors_json.map((m) => m.name).join('、') }}</view>
      </view>
      <view class="actions sep">
        <button class="small danger" @tap="removeFav(g.id)">取消收藏</button>
        <button class="small" @tap="toggle(g.id)">
          {{ state.compare.includes(g.id) ? '✓ 已对比' : '对比' }}
        </button>
        <button class="primary small-primary" :disabled="selected(g.id)" @tap="add(g.id)">
          {{ selected(g.id) ? '已加入' : '＋ 加入志愿表' }}
        </button>
      </view>
    </view>

    <view v-if="!items.length" class="panel empty" style="margin-top: 12px">
      <view>收藏夹还是空的，逛学校或专业时可以先把心仪专业组收藏起来</view>
      <button class="primary" style="margin-top: 12px" @tap="goRecommend()">去智能选校</button>
    </view>
    <GroupFillModal />
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import GroupFillModal from '../../components/GroupFillModal.vue'
import { request } from '../../utils/request'
import {
  state,
  loadSession,
  refreshPlans,
  toggleFavorite,
  selected,
  add,
  toggle,
  detail,
  fmt,
  goRecommend
} from '../../utils/store'

const items = ref([])

async function load() {
  items.value = await request('/favorites', 'GET', undefined, '')
  state.favorites = items.value.map((g) => g.id)
}

async function removeFav(id) {
  await toggleFavorite(id)
  await load()
}

onShow(async () => {
  await loadSession()
  if (state.user) {
    await Promise.all([load(), refreshPlans()])
  }
})
</script>
<style scoped>
.school {
  font-size: 16px;
  font-weight: 700;
}
.small-primary {
  padding: 5px 10px;
  font-size: 12px;
}
</style>
