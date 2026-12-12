<template>
  <view class="site-majors">
    <SiteHeader current="majors" />
  <view class="page">
    <view class="between">
      <text class="title">专业大全 · 按专业选校</text>
      <view class="chips">
        <button
          v-for="s in ['物理', '历史']"
          :key="s"
          class="chip"
          :class="{ on: subject === s }"
          @tap="switchSubject(s)"
        >
          {{ s }}类
        </button>
      </view>
    </view>

    <view class="panel" style="margin-top: 10px">
      <input
        class="field"
        v-model="keyword"
        placeholder="搜索专业名称，如：计算机、临床医学、法学"
        confirm-type="search"
        @input="debouncedLoad"
        @confirm="load"
      />
      <scroll-view scroll-x class="cat-strip">
        <button
          class="chip cat-chip"
          :class="{ on: activeCat === '全部' }"
          @tap="activeCat = '全部'"
        >
          全部门类
        </button>
        <button
          v-for="c in categories"
          :key="c.category"
          class="chip cat-chip"
          :class="{ on: activeCat === c.category }"
          @tap="activeCat = c.category"
        >
          {{ c.category }} ({{ c.major_count }})
        </button>
      </scroll-view>
    </view>

    <view v-for="cat in visibleCategories" :key="cat.category">
      <view class="between section">
        <text>{{ cat.category }}</text>
        <text class="sub">{{ cat.description }}</text>
      </view>
      <view class="catalog">
      <view
        v-for="m in cat.majors.slice(0,limits[cat.category] || 12)"
        :key="m.name"
        class="card"
        @tap="goMajorSchools(m.name)"
      >
        <view class="between">
          <text class="major-title">{{ m.name }}</text>
          <text class="badge steady">{{ m.group_count }} 个专业组 ›</text>
        </view>
        <view class="sub" style="margin-top: 5px">
          开设院校 {{ m.school_count }} 所 · 选科要求：{{ m.reselect_reqs.join(' / ') }}
        </view>
        <view class="facts">
          <view class="fact">
            <view class="number">{{ m.min_score }}–{{ m.max_score }}</view>
            <text class="sub">2025 分数区间</text>
          </view>
          <view class="fact">
            <view class="number">{{ fmt(m.min_rank) }}</view>
            <text class="sub">最高门槛位次</text>
          </view>
          <view class="fact">
            <view class="number">{{ m.min_tuition === m.max_tuition ? m.min_tuition : m.min_tuition + '起' }}</view>
            <text class="sub">年学费(元)</text>
          </view>
        </view>
      </view>
      </view>
      <button v-if="cat.majors.length > (limits[cat.category] || 12)" class="link" @tap="more(cat.category)">查看更多{{cat.category}}专业 ›</button>
    </view>

    <view v-if="!visibleCategories.length" class="empty">
      暂无匹配专业，请更换关键词或切换物理/历史科类
    </view>
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref, computed } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { request } from '../../utils/request'
import { activeProfile, loadSession, goMajorSchools, fmt } from '../../utils/store'

const subject = ref('物理')
const keyword = ref('')
const activeCat = ref('全部')
const categories = ref([])
const limits = ref({})
let revision = 0

function more(category) {
  limits.value[category] = (limits.value[category] || 12) + 24
}
let timer

const visibleCategories = computed(() => {
  if (activeCat.value === '全部') return categories.value
  return categories.value.filter((c) => c.category === activeCat.value)
})

async function load() {
  clearTimeout(timer)
  const q =
    '?year=2025&first_subject=' +
    encodeURIComponent(subject.value) +
    (keyword.value.trim() ? '&keyword=' + encodeURIComponent(keyword.value.trim()) : '')
  const token = ++revision
  const res = await request('/majors/categories' + q, 'GET', undefined, '')
  if (token !== revision) return
  limits.value = {}
  categories.value = res.categories || []
  if (
    activeCat.value !== '全部' &&
    !categories.value.some((c) => c.category === activeCat.value)
  ) {
    activeCat.value = '全部'
  }
}

function debouncedLoad() {
  clearTimeout(timer)
  timer = setTimeout(load, 250)
}

function switchSubject(s) {
  subject.value = s
  activeCat.value = '全部'
  load()
}

onShow(async () => {
  await loadSession()
  const user = activeProfile()
  if (user?.first_subject) subject.value = user.first_subject
  await load()
})
</script>
<style scoped>
.cat-strip {
  white-space: nowrap;
  margin-top: 6px;
}
.cat-chip {
  margin-right: 6px;
}
.major-title {
  font-size: 16px;
  font-weight: 700;
  color: #173959;
}
</style>
