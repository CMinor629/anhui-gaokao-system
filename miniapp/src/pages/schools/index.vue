<template>
  <view class="site-schools">
    <SiteHeader current="schools" />
  <view class="page">
    <view class="between">
      <view class="title">院校库</view>
      <view class="sub">安徽招生 · 2025 仿真数据</view>
    </view>
    <view class="panel" style="margin-top: 14px">
      <input
        class="field"
        v-model="keyword"
        placeholder="搜索大学名称或城市，如：合肥、南京大学"
        confirm-type="search"
        @input="later"
        @confirm="load"
      />
      <view class="filter-row">
        <text class="sub">省份</text>
        <view class="chips">
          <button
            class="chip"
            :class="{ on: province === '' }"
            @tap="province = ''; load()"
          >
            全部
          </button>
          <button
            v-for="p in showProvinces ? provinces : provinces.slice(0, 6)"
            :key="p"
            class="chip"
            :class="{ on: province === p }"
            @tap="province = p; load()"
          >
            {{ p }}
          </button>
          <button v-if="provinces.length > 6" class="link" @tap="showProvinces = !showProvinces">
            {{ showProvinces ? '收起' : '更多' }}{{ !showProvinces && province && !provinces.slice(0,6).includes(province) ? ' · '+province : '' }}
          </button>
        </view>
      </view>
      <view class="filter-row">
        <text class="sub">层次</text>
        <view class="chips">
          <button
            class="chip"
            :class="{ on: tag === '' }"
            @tap="tag = ''; load()"
          >
            全部
          </button>
          <button
            v-for="t in showTags ? tags : tags.slice(0, 6)"
            :key="t"
            class="chip"
            :class="{ on: tag === t }"
            @tap="tag = t; load()"
          >
            {{ t }}
          </button>
          <button v-if="tags.length > 6" class="link" @tap="showTags = !showTags">
            {{ showTags ? '收起' : '更多' }}{{ !showTags && tag && !tags.slice(0,6).includes(tag) ? ' · '+tag : '' }}
          </button>
        </view>
      </view>
    </view>

    <view class="section">院校列表（共 {{ schools.length }} 所）</view>

    <view class="catalog">
    <view v-for="s in schools.slice(0,visible)" :key="s.school_code" class="card">
      <view @tap="toggleExpand(s.school_code)">
        <view class="between">
          <text class="school-name">{{ s.school_name }}</text>
          <text class="badge steady">{{ s.group_count }} 个专业组 {{ expanded === s.school_code ? '∧' : '∨' }}</text>
        </view>
        <view class="sub" style="margin-top: 4px">
          {{ s.province }} · {{ s.city }}　{{ s.school_tags.join(' · ') }}　院校代码 {{ s.school_code }}
        </view>
        <view class="facts">
          <view class="fact">
            <view class="number">{{ s.min_score }}</view>
            <text class="sub">最低投档分</text>
          </view>
          <view class="fact">
            <view class="number">{{ fmt(s.min_rank) }}</view>
            <text class="sub">最高门槛位次</text>
          </view>
          <view class="fact">
            <view class="number">{{ s.total_plan_count }}</view>
            <text class="sub">总计划数</text>
          </view>
        </view>
      </view>

      <view v-if="expanded === s.school_code && expandedDetail" class="sep">
        <view
          v-for="g in expandedDetail.groups"
          :key="g.id"
          class="group-row"
          @tap="detail(g.id)"
        >
          <view class="between">
            <text class="number">{{ g.first_subject }} · {{ g.group_code }}组（{{ g.reselect_req }}）</text>
            <text class="link">详情 ›</text>
          </view>
          <view class="sub">
            2025 最低 {{ g.min_score }} 分 / {{ fmt(g.min_rank) }} 名 · 计划 {{ g.plan_count }} 人
          </view>
          <view class="sub">{{ g.majors_json.map((m) => m.name).join('、') }}</view>
        </view>
      </view>
    </view>

    </view>
    <button class="btn" v-if="schools.length > visible" @tap="visible+=24">加载更多院校</button>
    <view v-if="!schools.length && !pending" class="empty">暂无匹配院校</view>
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { request } from '../../utils/request'
import { detail, fmt } from '../../utils/store'

const keyword = ref('')
const province = ref('')
const tag = ref('')
const provinces = ref([])
const tags = ref([])
const schools = ref([])
const expanded = ref('')
const expandedDetail = ref(null)
const visible = ref(24)
const showProvinces = ref(false)
const showTags = ref(false)
const pending = ref(true)
let revision = 0
let timer

async function load() {
  clearTimeout(timer)
  const q = ['year=2025']
  if (province.value) q.push('province=' + encodeURIComponent(province.value))
  if (tag.value) q.push('school_tag=' + encodeURIComponent(tag.value))
  if (keyword.value.trim()) q.push('keyword=' + encodeURIComponent(keyword.value.trim()))
  const token = ++revision
  pending.value = true
  try {
    const result = await request('/schools?' + q.join('&'), 'GET', undefined, '')
    if (token !== revision) return
    visible.value = 24
    schools.value = result
  } finally {
    if (token === revision) pending.value = false
  }
}

function later() {
  clearTimeout(timer)
  timer = setTimeout(load, 250)
}

async function toggleExpand(code) {
  if (expanded.value === code) {
    expanded.value = ''
    expandedDetail.value = null
    return
  }
  expanded.value = code
  expandedDetail.value = null
  const result = await request('/schools/' + code + '?year=2025', 'GET', undefined, '')
  if (expanded.value === code) expandedDetail.value = result
}

onShow(async () => {
  const opts = await request('/filters?year=2025', 'GET', undefined, '')
  provinces.value = opts.provinces || []
  tags.value = opts.school_tags || []
  await load()
})
</script>
<style scoped>
.filter-row {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.filter-row > .sub {
  flex-shrink: 0;
  padding-top: 4px;
}
.school-name {
  font-size: 17px;
  font-weight: 700;
}
.group-row {
  padding: 8px 10px;
  background: #f8fafc;
  border-radius: 8px;
  margin-bottom: 8px;
}
</style>
