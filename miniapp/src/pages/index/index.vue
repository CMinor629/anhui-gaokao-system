<template>
  <view class="page">
    <view class="between mast">
      <view>
        <text class="brand">皖志愿</text>
        <text class="tag-pill">安徽 3+1+2</text>
      </view>
      <button v-if="state.user" class="small on" @tap="goMine">
        {{ state.user.nickname || state.user.username }} ›
      </button>
      <button v-else class="small primary" @tap="goAuth">登录 / 注册</button>
    </view>

    <!-- 考生档案主卡 -->
    <view v-if="state.user" class="profile" @tap="goMine">
      <image class="campus" src="/static/campus.png" mode="aspectFit" />
      <view class="between foreground">
        <text>{{ state.user.nickname || state.user.username }} · 考生档案</text>
        <text class="edit">修改成绩与偏好 ›</text>
      </view>
      <view class="scoreline">
        <text class="score">{{ state.user.score }}</text>
        分
        <text class="rank">省位次 {{ fmt(state.user.rank) }}</text>
      </view>
      <view class="subjects">
        {{ state.user.first_subject }} / {{ state.user.reselect_subjects.join(' · ') }}
        <text v-if="state.user.preferred_region"> · {{ state.user.preferred_region }}</text>
        <text v-if="state.user.budget_max"> · 学费≤{{ state.user.budget_max }}</text>
      </view>
      <view v-if="batchStatus" class="batch-pill" :class="batchStatus.cls">
        {{ batchStatus.text }}
      </view>
    </view>

    <view v-else class="profile guest">
      <image class="campus" src="/static/campus.png" mode="aspectFit" />
      <view class="foreground">
        <view class="guest-title">科学填报安徽 45 个平行志愿</view>
        <view class="subjects">
          登录/注册保存成绩与多套方案，或一键体验 600 分示例档案
        </view>
        <view class="actions" style="margin-top: 12px">
          <button class="guest-btn solid" @tap="goAuth">登录 / 注册</button>
          <button class="guest-btn ghost" @tap="tryDemo">一键体验</button>
        </view>
      </view>
    </view>

    <!-- 核心功能金刚区（8 宫格） -->
    <view class="panel grid-panel">
      <view class="grid">
        <view
          v-for="item in entries"
          :key="item.key"
          class="grid-item"
          @tap="item.action()"
        >
          <view class="grid-icon" :style="{ background: item.bg, color: item.color }">
            {{ item.icon }}
          </view>
          <view class="grid-name">{{ item.name }}</view>
          <view class="grid-desc">{{ item.desc }}</view>
        </view>
      </view>
    </view>

    <!-- 当前志愿方案进度条 -->
    <view v-if="state.user && state.plan" class="panel" @tap="goPlan">
      <view class="between">
        <view>
          <text class="section" style="margin: 0">当前方案 · {{ state.plan.plan_name }}</text>
          <view class="sub">
            已填 {{ state.plan.items.length }} / 45 志愿 · 支持一键防倒挂与 Excel 导出
          </view>
        </view>
        <text class="link">去管理 ›</text>
      </view>
      <view class="meter">
        <view :style="{ width: (100 * state.plan.items.length) / 45 + '%' }" />
      </view>
    </view>

    <!-- 热门专业直达 -->
    <view class="between section">
      <text>按热门专业选学校</text>
      <text class="link" @tap="goMajors">全部专业分类 ›</text>
    </view>
    <view class="panel">
      <view class="chips">
        <button
          v-for="m in hotMajors"
          :key="m.name"
          class="chip major-chip"
          @tap="goMajorSchools(m.name)"
        >
          {{ m.name }}
          <text class="sub">({{ m.group_count }}组)</text>
        </button>
      </view>
    </view>

    <!-- 为你精选推荐预览 -->
    <view class="between section">
      <text>
        为你精选（最贴合位次）
        <text class="sub" v-if="previewTotal">共 {{ previewTotal }} 组可报</text>
      </text>
      <text class="link" @tap="goRecommend()">查看全部 ›</text>
    </view>
    <view v-for="g in preview" :key="g.id" class="card">
      <view @tap="detail(g.id)">
        <view class="between">
          <view class="row">
            <text class="badge" :class="tone(g.gradient_tag)">
              {{ g.gradient_tag }}
            </text>
            <text class="gap-pill" v-if="g.equivalent_score_gap !== undefined">
              {{ gapText(g.equivalent_score_gap) }}
            </text>
          </view>
          <text
            v-if="g.admission_probability !== undefined"
            class="prob-pill"
            :class="probTone(g.admission_probability)"
            @tap.stop="showProbDisclaimer"
          >
            参考概率 {{ g.admission_probability }}% <text class="info-icon">ⓘ</text>
          </text>
        </view>
        <view class="school">
          {{ g.school_name }}
          <text v-if="g.campus && g.campus !== '主校区'" class="campus-tag">{{ g.campus }}</text>
          <text v-if="g.batch && g.batch !== '本科批'" class="batch-tag">
            {{ g.batch_sub_type ? '提前批-' + g.batch_sub_type : g.batch }}
          </text>
          <text class="sub"> {{ g.group_code }}组 ›</text>
        </view>
        <view class="sub">
          {{ g.province }} · {{ g.city }}　{{ g.school_tags_json.join(' · ') }}　最低 {{ g.min_score }} 分 / {{ fmt(g.min_rank) }} 名
        </view>
        <view class="majors-line">{{ g.majors_json.map((m) => m.name).join('、') }}</view>
      </view>
      <view class="actions sep">
        <button class="small" @tap="toggleFavorite(g.id)">
          {{ isFavorited(g.id) ? '★ 已收藏' : '☆ 收藏' }}
        </button>
        <button class="small" @tap="toggle(g.id)">
          {{ state.compare.includes(g.id) ? '✓ 已对比' : '对比' }}
        </button>
        <button class="primary small-primary" :disabled="selected(g.id)" @tap="add(g.id)">
          {{ selected(g.id) ? '已加入' : '＋ 加入志愿表' }}
        </button>
      </view>
    </view>

    <view class="disclaimer-bar" style="margin-top: 10px">
      ⓘ {{ DATA_DISCLAIMER }}
    </view>
    <GroupFillModal />
  </view>
</template>
<script setup>
import { ref } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import GroupFillModal from '../../components/GroupFillModal.vue'
import { request } from '../../utils/request'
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
  probTone,
  gapText,
  showProbDisclaimer,
  fmt,
  goRecommend,
  goMajors,
  goMajorSchools,
  goSchools,
  goScoreRank,
  goPlan,
  goCompare,
  goFavorites,
  goMine,
  goAuth
} from '../../utils/store'

const hotMajors = ref([])
const preview = ref([])
const previewTotal = ref(0)
const batchStatus = ref(null)

const entries = [
  { key: 'rec', icon: '选', name: '智能选校', desc: '冲稳保精准筛', bg: '#e8f0fe', color: '#1d4ed8', action: () => goRecommend() },
  { key: 'maj', icon: '专', name: '按专业选校', desc: '学科分类查校', bg: '#ecfdf5', color: '#047857', action: () => goMajors() },
  { key: 'sch', icon: '校', name: '查大学', desc: '院校与专业组', bg: '#fef3c7', color: '#b45309', action: () => goSchools() },
  { key: 'sr', icon: '位', name: '一分一段', desc: '位次涨跌模拟', bg: '#f3e8ff', color: '#7e22ce', action: () => goScoreRank() },
  { key: 'auto', icon: '表', name: '一键生成', desc: '45志愿草稿', bg: '#ffe4e6', color: '#be123c', action: () => goPlan() },
  { key: 'cmp', icon: '比', name: '院校对比', desc: '同屏看优劣', bg: '#e0f2fe', color: '#0369a1', action: () => goCompare() },
  { key: 'fav', icon: '藏', name: '备选收藏', desc: '心仪院校篮', bg: '#fef9c3', color: '#a16207', action: () => goFavorites() },
  { key: 'ai', icon: '诊', name: '体检与AI', desc: '8项防退档', bg: '#e0e7ff', color: '#4338ca', action: () => goPlan() }
]

async function loadHomeData() {
  const user = await loadSession()
  if (user) {
    await Promise.all([refreshPlans(), refreshFavorites()])
  }
  const subject = user?.first_subject || '物理'
  const electives = user?.reselect_subjects || ['化学', '生物']
  const rank = user?.rank || 26000

  const [cat, rec, lines] = await Promise.all([
    request('/majors/categories?year=2025&first_subject=' + encodeURIComponent(subject), 'GET', undefined, ''),
    request('/recommend', 'POST', {
      first_subject: subject,
      reselect_subjects: electives,
      rank,
      sort_by: 'fit',
      page: 1,
      page_size: 4
    }, ''),
    request('/batch-line?year=2025&first_subject=' + encodeURIComponent(subject), 'GET', undefined, '', { silent: true }).catch(() => [])
  ])
  hotMajors.value = (cat.hot_majors || []).slice(0, 8)
  preview.value = rec.items || []
  previewTotal.value = rec.total || 0

  if (user && Array.isArray(lines) && lines.length) {
    const ug = lines.find((x) => x.batch_name === '本科批')
    const sp = lines.find((x) => x.batch_name === '特殊类型招生控制线')
    if (ug) {
      const diff = user.score - ug.score
      if (diff < 0) {
        batchStatus.value = { cls: 'warn', text: `⚠ 低于本科线(${ug.score}分) ${Math.abs(diff)} 分 · 请关注高职专科批` }
      } else if (diff <= 15) {
        batchStatus.value = { cls: 'warn', text: `⚠ 本科压线 +${diff} 分(本科线${ug.score}) · 建议保底≥50%` }
      } else if (sp && user.score >= sp.score) {
        batchStatus.value = { cls: 'ok', text: `✓ 超特控线(${sp.score}分) +${user.score - sp.score} 分 · 超本科线 +${diff} 分` }
      } else {
        batchStatus.value = { cls: 'ok', text: `✓ 已过本科线(${ug.score}分) +${diff} 分` }
      }
    }
  } else {
    batchStatus.value = null
  }
}

async function tryDemo() {
  await demoLogin()
  await loadHomeData()
}

onShow(() => {
  loadHomeData()
})
</script>
<style scoped>
.mast {
  margin: 0 1px 12px;
}
.brand {
  font-size: 22px;
  font-weight: 800;
  color: #173959;
  letter-spacing: 1px;
}
.tag-pill {
  margin-left: 8px;
  font-size: 11px;
  color: #1d4ed8;
  background: #e8efff;
  padding: 2px 7px;
  border-radius: 999px;
}
.profile {
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, #16448c, #2563eb);
  color: white;
  border-radius: 16px;
  padding: 16px 18px;
  margin-bottom: 12px;
}
.campus {
  position: absolute;
  right: -16px;
  bottom: -8px;
  width: 156px;
  height: 90px;
  opacity: 0.9;
}
.foreground,
.scoreline,
.subjects {
  position: relative;
}
.guest-title {
  font-size: 18px;
  font-weight: 700;
  margin-bottom: 4px;
}
.guest-btn {
  font-size: 13px;
  padding: 6px 14px;
  border-radius: 8px;
  margin: 0;
  line-height: 1.4;
}
.guest-btn.solid {
  background: white;
  color: #16448c;
  font-weight: 700;
}
.guest-btn.ghost {
  background: rgba(255, 255, 255, 0.2);
  color: white;
  border: 1px solid rgba(255, 255, 255, 0.45);
}
.edit,
.subjects {
  font-size: 12px;
  color: #e8f2ff;
}
.edit {
  border-bottom: 1px solid #9bb7e7;
}
.scoreline {
  margin: 4px 0;
}
.score {
  font: 700 40px/1.25 Arial;
}
.rank {
  margin-left: 10px;
}
.grid-panel {
  padding: 12px 8px;
}
.grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px 4px;
}
.grid-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}
.grid-icon {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 17px;
  font-weight: 800;
  margin-bottom: 5px;
}
.grid-name {
  font-size: 12px;
  font-weight: 700;
  color: #192e47;
}
.grid-desc {
  font-size: 10px;
  color: #6b7f96;
  margin-top: 1px;
}
.meter {
  height: 7px;
  border-radius: 4px;
  background: #e6ecf4;
  margin-top: 10px;
  overflow: hidden;
}
.meter view {
  height: 100%;
  background: #2563eb;
}
.major-chip {
  background: #f3f6fb;
  color: #1e3a5f;
}
.school {
  font-size: 18px;
  font-weight: 700;
  margin: 6px 0 3px;
}
.majors-line {
  margin-top: 6px;
  font-size: 13px;
  color: #2c4159;
}
.small-primary {
  padding: 5px 10px;
  font-size: 12px;
}
.batch-pill {
  display: inline-block;
  margin-top: 8px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
}
.batch-pill.ok {
  background: rgba(16, 185, 129, 0.22);
  color: #ecfdf5;
}
.batch-pill.warn {
  background: rgba(245, 158, 11, 0.28);
  color: #fef3c7;
}
</style>
