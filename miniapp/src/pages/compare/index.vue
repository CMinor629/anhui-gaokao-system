<template>
  <view class="site-compare">
    <SiteHeader current="compare" />
    <view class="page">
      <view class="between">
        <text class="title">专业组横向对比</text>
        <text class="sub">已选 {{ state.compare.length }} / 3</text>
      </view>
      <view v-if="groups.length < 2" class="panel empty">
        <view>
          {{
            groups.length
              ? '再选择一个专业组即可对比'
              : '选择 2–3 个专业组开始对比'
          }}
        </view>
        <view v-for="g in groups" :key="g.id">
          {{ g.school_name }} {{ g.group_code }}组
          <text class="link" @tap="remove(g.id)">移除</text>
        </view>
        <view class="actions">
          <button class="btn" @tap="goRecommend()">去选校勾选</button>
          <button class="primary" @tap="example">快捷示例对比</button>
        </view>
      </view>
      <scroll-view v-else scroll-x class="table">
        <view class="matrix" :style="{ minWidth: groups.length * 165 + 'px' }">
          <view class="matrix-row">
            <view class="cell" v-for="g in groups" :key="g.id">
              <view class="school" @tap="detail(g.id)">
                {{ g.school_name }} ›
              </view>
              <view class="sub">{{ g.group_code }}组 · {{ g.batch }}</view>
              <button class="link" @tap="remove(g.id)">移除</button>
            </view>
          </view>
          <view v-for="row in rows" :key="row.label">
            <view class="metric">{{ row.label }}</view>
            <view class="matrix-row">
              <view class="cell" v-for="(value, i) in row.values" :key="i">
                {{ value }}
              </view>
            </view>
          </view>
          <view class="matrix-row">
            <view v-for="g in groups" :key="g.id" class="cell">
              <button
                class="primary"
                :disabled="selected(g.id)"
                @tap="add(g.id)"
              >
                {{ selected(g.id) ? '已加入' : '加入志愿表' }}
              </button>
            </view>
          </view>
        </view>
      </scroll-view>
      <GroupFillModal />
    </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref, computed } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import GroupFillModal from '../../components/GroupFillModal.vue'
import {
  state,
  activeProfile,
  loadSession,
  refreshPlans,
  selected,
  toggle,
  add,
  fmt,
  detail,
  goRecommend
} from '../../utils/store'
import { request, notice } from '../../utils/request'

const groups = ref([])
let ticket = 0

async function load() {
  const t = ++ticket
  const ids = [...state.compare]
  const data =
    ids.length >= 2
      ? await request('/groups/compare', 'POST', { group_ids: ids })
      : ids.length
        ? [await request('/groups/' + ids[0])]
        : []
  if (ticket === t) groups.value = data
}

async function remove(id) {
  toggle(id)
  await load()
}

async function example() {
  const u = activeProfile()
  const r = await request('/recommend', 'POST', {
    rank: u?.rank || 26000,
    first_subject: u?.first_subject || '物理',
    reselect_subjects: u?.reselect_subjects || ['化学', '生物'],
    sort_by: 'fit',
    page_size: 3
  })
  for (const g of r.items) {
    if (state.compare.length >= 2) break
    if (!state.compare.includes(g.id)) toggle(g.id)
  }
  if (state.compare.length < 2) notice('可选专业组不足两个')
  await load()
}

const rows = computed(() => {
  const data = groups.value.map(fields)
  return (data[0] || []).map(([label], index) => ({
    label,
    values: data.map((column) => column[index][1])
  }))
})

function fields(g) {
  const fees = g.majors_json.map((m) => m.tuition)
  return [
    ['2025 最低分 / 位次', g.min_score + ' 分 / ' + fmt(g.min_rank) + ' 名'],
    ...[2023, 2024, 2025].map((y) => [
      y + ' 年最低位次',
      g.history_ranks_json.find((h) => h.year === y)?.min_rank || '—'
    ]),
    ['选科要求', g.first_subject + ' / ' + g.reselect_req],
    ['城市与院校属性', [g.city, ...g.school_tags_json].join(' · ')],
    ['学费范围', Math.min(...fees) + '–' + Math.max(...fees) + ' 元/年'],
    ['代表专业', g.majors_json.map((m) => m.name).join('、')],
    ['风险提示', g.risk_tags_json.join(' · ') || '暂无标签']
  ]
}

onShow(async () => {
  await loadSession()
  await Promise.all([load(), refreshPlans()])
})
</script>
<style scoped>
.table,
.empty {
  margin-top: 16px;
}
.matrix {
  background: white;
  border-radius: 12px;
  overflow: hidden;
}
.matrix-row {
  display: flex;
  align-items: stretch;
}
.school {
  color: #164fae;
  font-size: 17px;
  font-weight: bold;
  cursor: pointer;
}
.cell {
  flex: 1;
  min-width: 0;
  padding: 14px;
  line-height: 1.7;
}
.cell + .cell {
  border-left: 1px solid #e8edf5;
}
.metric {
  padding: 8px 14px;
  font-weight: 600;
  background: #eaf1fc;
  color: #425d81;
}
.empty .actions {
  justify-content: center;
}
@media (min-width: 980px) {
  .cell,
  .metric {
    padding: 12px 24px;
    font-size: 16px;
  }
  .school {
    font-size: 20px;
  }
}
</style>
