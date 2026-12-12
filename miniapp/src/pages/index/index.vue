<template>
  <view class="home">
    <SiteHeader current="index" />
    <view class="hero">
      <image
        class="panorama"
        src="/static/anhui-campus.jpg"
        mode="scaleToFill"
      />
      <view class="wrap headline">
        <view class="eyebrow">
          安徽 3+1+2 新高考
          <text>·</text>
          2025 仿真数据
        </view>
        <view class="heading">
          高考志愿
          <text>智能填报</text>
        </view>
        <view class="search">
          <image src="/static/nav/search.png" />
          <input
            v-model="keyword"
            placeholder="搜索院校名称或专业"
            confirm-type="search"
            @confirm="search"
          />
          <button class="flat search-action" @tap="search">搜索</button>
        </view>
      </view>
    </view>
    <view class="wrap body-wrap">
      <view class="sheet calculator">
        <view class="batch-links">
          <button
            v-for="s in sections"
            :key="s.key"
            class="flat batch-entry"
            :class="{ chosen: sectionFor(batch).key === s.key }"
            @tap="enter(s.batches[0])"
          >
            {{ s.label }}填报
            <text>›</text>
          </button>
        </view>
        <view class="formpart score-part">
          <view class="label">
            高考分数
            <text class="hint">
              {{ state.user ? '当前档案' : state.trial ? '试算' : '示例' }}
            </text>
          </view>
          <view class="score-field">
            <input
              aria-label="高考分数"
              type="number"
              maxlength="3"
              v-model="draft.score"
              @confirm="submit"
            />
            <text>分</text>
          </view>
        </view>
        <view class="formpart first">
          <view class="label">首选科目</view>
          <view class="choice-row">
            <button
              v-for="s in ['物理', '历史']"
              :key="s"
              class="flat pick"
              :class="{ chosen: draft.first_subject === s }"
              @tap="draft.first_subject = s"
            >
              {{ s }}
            </button>
          </view>
        </view>
        <view class="formpart electives">
          <view class="label">
            再选科目
            <text class="hint">选 2 门</text>
          </view>
          <view class="choice-row">
            <button
              v-for="s in subjects"
              :key="s"
              class="flat pick"
              :class="{ chosen: draft.reselect_subjects.includes(s) }"
              @tap="elect(s)"
            >
              {{ s }}
            </button>
          </view>
        </view>
        <button class="flat start" :disabled="busy" @tap="submit">
          {{ sectionFor(batch).label }}选校
          <image src="/static/nav/arrow.png" />
        </button>
      </view>
      <view class="main-grid">
        <view class="sheet results">
          <view class="spread">
            <view class="choice-row">
              <view class="block-title">院校推荐</view>
              <picker
                :range="batches"
                :value="batchIndex"
                @change="changeBatch"
              >
                <view class="batch-picker">{{ batches[batchIndex] }} ▾</view>
              </picker>
            </view>
            <button class="flat more" @tap="openList">全部筛选　›</button>
          </view>
          <view class="context">
            {{
              state.user ? '我的档案' : state.trial ? '试算结果' : '示例推荐'
            }}
            · {{ profile.first_subject }} /
            {{ profile.reselect_subjects.join('、') }} · {{ profile.score }} 分
            · 省位次 {{ fmt(profile.rank) }}
          </view>
          <view
            v-if="line && (state.user || state.trial)"
            class="context"
            @tap="goScoreRank"
          >
            模拟本科线 {{ line.score }} 分 ·
            {{ profile.score >= line.score ? '高出' : '低于' }}
            {{ Math.abs(profile.score - line.score) }} 分
            <text v-if="profile.score < line.score" class="alerts">
              · 可切换至高职专科批
            </text>
            <text v-if="profile.budget_max">
              · 年学费 ≤ {{ profile.budget_max }} 元
            </text>
          </view>
          <view class="bands">
            <button
              class="flat band"
              v-for="t in bands"
              :key="t"
              :class="{ active: tab === t }"
              @tap="changeTab(t)"
            >
              {{ t }}
              <text>{{ t === '全部' ? sum : counts[t] || 0 }}</text>
            </button>
          </view>
          <view v-if="error" class="empty" @tap="loadPreview">
            数据加载失败，点击重试
          </view>
          <view v-else-if="loading" class="empty">正在匹配专业组…</view>
          <view v-else-if="!preview.length" class="empty">
            该梯度暂无匹配结果，请尝试其他梯度
          </view>
          <view v-for="g in preview" :key="g.id" class="result">
            <view class="group" @tap="detail(g.id)">
              <view class="school-line">
                <text class="band-mark" :class="tone(g.gradient_tag)">
                  {{ g.macro_gradient }}
                </text>
                <text class="school-name">{{ g.school_name }}</text>
                <text class="code">{{ g.group_code }}组</text>
                <text v-if="g.batch && g.batch !== '本科批'" class="batch-tag">
                  {{ g.batch
                  }}{{ g.batch_sub_type ? ' · ' + g.batch_sub_type : '' }}
                </text>
              </view>
              <view class="meta">
                {{ g.province }} · {{ g.city }}　{{
                  g.school_tags_json.slice(0, 3).join(' / ')
                }}　{{
                  g.reselect_req === '不限'
                    ? '再选不限'
                    : '须选' + g.reselect_req
                }}
              </view>
              <view v-if="g.campus && g.campus !== '主校区'" class="alerts">
                {{ g.campus }}
              </view>
              <view class="subject-line">
                {{ g.majors_json.map((m) => m.name).join('、') }}
              </view>
              <view class="alerts" v-if="g.risk_tags_json.length">
                {{ g.risk_tags_json.join(' · ') }}
              </view>
            </view>
            <view class="stat">
              <text>{{ g.min_score }}</text>
              最低分
            </view>
            <view class="stat">
              <text>{{ fmt(g.min_rank) }}</text>
              最低位次
            </view>
            <view class="options">
              <button
                class="flat add"
                :disabled="selected(g.id)"
                @tap="add(g.id)"
              >
                {{ selected(g.id) ? '已加入' : '＋ 加志愿' }}
              </button>
              <view class="choice-row">
                <button class="flat text-op" @tap="toggle(g.id)">
                  {{ state.compare.includes(g.id) ? '已选对比' : '对比' }}
                </button>
                <button class="flat text-op" @tap="toggleFavorite(g.id)">
                  {{ isFavorited(g.id) ? '已收藏' : '收藏' }}
                </button>
              </view>
            </view>
          </view>
          <button class="flat all" @tap="openList">
            查看{{ tab }}专业组（{{ tab === '全部' ? sum : counts[tab] || 0 }}）
            ›
          </button>
        </view>
        <view class="rail">
          <view class="sheet tools">
            <view class="block-title">填报工具</view>
            <view class="tool-grid">
              <button
                class="flat tool"
                v-for="(t, i) in tools"
                :key="t.icon"
                @tap="useTool(i)"
              >
                <view class="symbol" :class="t.icon">
                  <image :src="'/static/nav/' + t.icon + '.png'" />
                </view>
                {{ t.name
                }}{{
                  t.icon === 'compare' && state.compare.length
                    ? ' (' + state.compare.length + ')'
                    : ''
                }}
              </button>
            </view>
          </view>
          <view class="sheet plan-link" v-if="state.plan" @tap="goPlan">
            <view class="spread">
              <view class="block-title">我的志愿表</view>
              <text>去管理 ›</text>
            </view>
            <view class="context">
              {{ state.plan.plan_name }} · 已填 {{ state.plan.items.length }} /
              {{ state.plan.batch_limit || 45 }}
            </view>
            <view class="meter">
              <view
                :style="{
                  width:
                    (100 * state.plan.items.length) /
                      (state.plan.batch_limit || 45) +
                    '%'
                }"
              />
            </view>
          </view>
          <view v-if="hotMajors.length" class="sheet popular">
            <view class="spread">
              <view class="block-title">热门专业</view>
              <button class="flat more" @tap="goMajors">专业库 ›</button>
            </view>
            <button
              v-for="(m, i) in hotMajors"
              :key="m.name"
              class="flat major"
              @tap="goMajorSchools(m.name)"
            >
              <text class="order">{{ i + 1 }}</text>
              {{ m.name }}
              <text class="amount">{{ m.group_count }} 组</text>
            </button>
          </view>
          <button v-if="!state.user" class="flat all demo" @tap="tryDemo">
            体验演示账号 ›
          </button>
        </view>
      </view>
      <view class="foot">{{ DATA_DISCLAIMER }}</view>
    </view>
    <GroupFillModal />
  </view>
</template>

<script setup>
import { reactive, ref, computed } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { sections, sectionFor } from '../../utils/batches'
import { request, notice } from '../../utils/request'
import SiteHeader from '../../components/SiteHeader.vue'
import GroupFillModal from '../../components/GroupFillModal.vue'
import {
  DATA_DISCLAIMER,
  state,
  loadSession,
  demoLogin,
  refreshPlans,
  refreshFavorites,
  isFavorited,
  toggleFavorite,
  selected,
  add,
  toggle,
  detail,
  tone,
  fmt,
  goRecommend,
  goMajors,
  goMajorSchools,
  goSchools,
  goScoreRank,
  goPlan,
  goCompare,
  goAssistant,
  goFavorites,
  activeProfile,
  setTrial,
  planTool,
  preferences
} from '../../utils/store'

const keyword = ref('')
const subjects = ['化学', '生物', '思想政治', '地理']
const bands = ['全部', '难冲', '冲', '稳', '保', '超保']
const profile = computed(activeProfile)
const draft = reactive({ score: '', first_subject: '', reselect_subjects: [] })
const batches = [
  '本科批',
  '本科提前批',
  '专项计划',
  '高职专科批',
  '高职专科提前批'
]
const batchIndex = ref(0)
const batch = computed(() => batches[batchIndex.value])
function enter(value) {
  batchIndex.value = batches.indexOf(value)
  tab.value = '全部'
  loadPreview()
  submit('batch_type=' + encodeURIComponent(value))
}
const line = ref(null)
function changeBatch(e) {
  batchIndex.value = Number(e.detail.value)
  tab.value = '全部'
  loadPreview()
}
const tab = ref('全部')
const counts = ref({})
const sum = computed(() =>
  Object.values(counts.value).reduce((a, b) => a + b, 0)
)
const hotMajors = ref([])
const preview = ref([])
const busy = ref(false)
const loading = ref(true)
const error = ref(false)
let revision = 0
const tools = [
  { icon: 'building', name: '查大学', action: goSchools },
  { icon: 'book', name: '查专业', action: goMajors },
  { icon: 'chart', name: '一分一段', action: goScoreRank },
  { icon: 'compare', name: '院校对比', action: goCompare },
  { icon: 'pen', name: '生成草稿', action: () => planTool('draft') },
  { icon: 'checked', name: '风险体检', action: () => planTool('risk') },
  { icon: 'spark', name: 'AI 助手', action: goAssistant },
  { icon: 'star', name: '我的收藏', action: goFavorites }
]
function useTool(i) {
  tools[i].action()
}
function elect(s) {
  const list = draft.reselect_subjects
  if (list.includes(s)) draft.reselect_subjects = list.filter((v) => v !== s)
  else if (list.length < 2) list.push(s)
  else notice('请先取消一门再选科目')
}
function search() {
  if (!keyword.value.trim()) return notice('请输入院校名称或专业')
  submit(
    'batch_type=' +
      encodeURIComponent(batch.value) +
      '&keyword=' +
      encodeURIComponent(keyword.value.trim())
  )
}
function openList() {
  submit(
    'macro_gradient=' +
      encodeURIComponent(tab.value) +
      '&batch_type=' +
      encodeURIComponent(batch.value)
  )
}
function changeTab(t) {
  if (t === tab.value) return
  tab.value = t
  loadPreview()
}
async function loadPreview() {
  const token = ++revision
  preview.value = []
  loading.value = true
  error.value = false
  const u = profile.value
  try {
    const result = await request(
      '/recommend',
      'POST',
      {
        ...preferences(u),
        first_subject: u.first_subject,
        reselect_subjects: u.reselect_subjects,
        year: u.year,
        rank: u.rank,
        batch_type: batch.value,
        macro_gradient: tab.value,
        sort_by: 'fit',
        page_size: 5
      },
      ''
    )
    if (token !== revision) return
    preview.value = result.items
    counts.value = result.gradient_counts
  } catch {
    if (token === revision) error.value = true
  } finally {
    if (token === revision) loading.value = false
  }
}
async function submit(query) {
  if (busy.value) return
  if (!/^\d+$/.test(String(draft.score)) || Number(draft.score) > 750)
    return notice('请输入 0–750 的整数分数')
  if (draft.reselect_subjects.length !== 2) return notice('请选择两门再选科目')
  const u = profile.value
  const score = Number(draft.score)
  const first_subject = draft.first_subject
  const reselect_subjects = [...draft.reselect_subjects]
  const changed =
    score !== u.score ||
    first_subject !== u.first_subject ||
    !reselect_subjects.every((s) => u.reselect_subjects.includes(s))
  busy.value = true
  try {
    if (state.user && changed) {
      const ok = await new Promise((resolve) =>
        uni.showModal({
          title: '更新成绩档案？',
          content:
            '将按新的成绩和选科重新计算各方案梯度，请重新进行风险体检和诊断。',
          confirmText: '更新并选校',
          success: (r) => resolve(r.confirm),
          fail: () => resolve(false)
        })
      )
      if (!ok) return
      state.user = await request('/auth/me/profile', 'POST', {
        first_subject,
        reselect_subjects,
        score,
        year: u.year,
        nickname: u.nickname,
        budget_max: u.budget_max,
        foreign_language: u.foreign_language,
        preferred_region: u.preferred_region,
        health_limits: u.health_limits,
        single_subject_scores: u.single_subject_scores
      })
    } else if (!state.user && (changed || !state.trial)) {
      const { rank } = await request(
        '/score-to-rank?year=2025&first_subject=' +
          encodeURIComponent(first_subject) +
          '&score=' +
          score
      )
      setTrial({ first_subject, reselect_subjects, score, rank, year: 2025 })
    }
    if (changed) tab.value = '全部'
    goRecommend(
      typeof query === 'string'
        ? query
        : 'batch_type=' + encodeURIComponent(batch.value)
    )
  } catch {
    // request() already shows the server's message. Keep the draft for retry.
  } finally {
    busy.value = false
  }
}
async function init() {
  state.planAction = ''
  await loadSession()
  const u = profile.value
  draft.score = String(u.score)
  draft.first_subject = u.first_subject
  draft.reselect_subjects = [...u.reselect_subjects]
  if (state.user) await Promise.all([refreshPlans(), refreshFavorites()])
  loadPreview()
  const suffix =
    '?year=2025&first_subject=' + encodeURIComponent(u.first_subject)
  const [cat, lines] = await Promise.all([
    request('/majors/categories' + suffix, 'GET', undefined, '').catch(
      () => null
    ),
    request('/batch-line' + suffix, 'GET', undefined, '', {
      silent: true
    }).catch(() => [])
  ])
  hotMajors.value = cat?.hot_majors?.slice(0, 6) || []
  line.value = lines.find((item) => item.batch_name === '本科批')
}
async function tryDemo() {
  await demoLogin()
  await init()
}
onShow(init)
</script>

<style scoped>
@import './home.css';
</style>
