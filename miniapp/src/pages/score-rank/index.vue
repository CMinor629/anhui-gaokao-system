<template>
  <view class="site-score-rank">
    <SiteHeader current="score-rank" />
  <view class="page">
    <view class="disclaimer-bar">
      ⓘ {{ DATA_DISCLAIMER }}
    </view>

    <view class="panel">
      <view class="title">安徽 2025 一分一段与批次线</view>
      <view class="chips" style="margin: 10px 0 6px">
        <button
          v-for="s in ['物理', '历史']"
          :key="s"
          class="chip"
          :class="{ on: subject === s }"
          @tap="subject = s; query()"
        >
          {{ s }}类
        </button>
      </view>
      <view class="row">
        <input
          class="field"
          style="flex: 1"
          type="number"
          v-model="scoreInput"
          placeholder="输入高考分数（如 600）"
          @confirm="query"
        />
        <button class="primary" @tap="query">查位次</button>
      </view>
      <view v-if="data?.is_clamped" class="warning medium">
        输入分数超出 2025 年{{ data.first_subject }}类分档表范围 [{{ data.min_score }}, {{ data.max_score }}]，已按边界 {{ data.score }} 分展示区间。
      </view>
    </view>

    <!-- 2025 批次控制线卡片 -->
    <view v-if="batchLines.length" class="panel">
      <view class="between" style="margin-bottom: 8px">
        <text class="section" style="margin: 0">2025 安徽{{ subject }}类批次控制线</text>
        <text class="sub">含上线人数</text>
      </view>
      <view class="line-grid">
        <view v-for="b in batchLines" :key="b.batch_name" class="line-box">
          <view class="sub">{{ b.batch_name.replace('招生控制线', '线') }}</view>
          <view class="line-score number">{{ b.score }} 分</view>
          <view class="sub">上线 {{ fmt(b.online_count) }} 人</view>
        </view>
      </view>
    </view>

    <template v-if="data">
      <view class="panel highlight">
        <view class="between">
          <text class="sub">2025 安徽{{ data.first_subject }}类 · 查询结果</text>
          <text v-if="undergradDiffText" class="diff-chip">{{ undergradDiffText }}</text>
        </view>
        <view class="between" style="margin-top: 8px">
          <view>
            <text class="big">{{ data.score }}</text> 分
          </view>
          <view>
            省位次 <text class="big">{{ fmt(data.rank) }}</text> 名
          </view>
        </view>
      </view>

      <!-- 跨年等效位次换算（2024 <-> 2025） -->
      <view v-if="eqRank" class="panel">
        <view class="between">
          <text class="section" style="margin: 0">跨年等效位次换算（2025 → 2024）</text>
          <text class="badge steady">新高考3+1+2可比</text>
        </view>
        <view v-if="eqRank.comparable" class="eq-box">
          <view class="between">
            <text class="sub">2025 年位次 {{ fmt(eqRank.source_rank) }}（{{ eqRank.source_score }}分）</text>
            <text class="number">2024 同分位次 {{ fmt(eqRank.equivalent_rank) }}</text>
          </view>
          <view class="sub" style="margin-top: 4px">
            对应 2024 年等效分数约 {{ eqRank.equivalent_score }} 分 · 仅 2024 与 2025 年同为新高考 3+1+2 口径可直接换算，2023 年及以前老高考文理分科数据不可比。
          </view>
        </view>
        <view v-else class="warning medium">{{ eqRank.reason }}</view>
      </view>

      <view class="section">涨跌分模拟（多考/少考 5–10 分的可报变化）</view>
      <view class="panel">
        <view
          v-for="sim in data.simulations"
          :key="sim.delta"
          class="between sim-row"
          :class="{ current: sim.delta === 0 }"
        >
          <view>
            <text class="number">
              {{ sim.delta > 0 ? '+' + sim.delta : sim.delta === 0 ? '当前' : sim.delta }} 分
              （{{ sim.score }} 分）
            </text>
            <view class="sub">省位次 {{ fmt(sim.rank) }}</view>
          </view>
          <view class="sub">
            冲 {{ sim.gradient_counts['冲'] }} · 稳 {{ sim.gradient_counts['稳'] }} · 保 {{ sim.gradient_counts['保'] }}
          </view>
        </view>
      </view>

      <view class="section">周边一分一段表（±10 分）</view>
      <view class="panel">
        <view
          v-for="pt in data.points"
          :key="pt.score"
          class="between pt-row"
          :class="{ current: pt.is_current }"
        >
          <text class="number">{{ pt.score }} 分</text>
          <text>省位次 {{ fmt(pt.rank) }} 名</text>
        </view>
      </view>
    </template>
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref, computed } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { request, notice } from '../../utils/request'
import { DATA_DISCLAIMER, activeProfile, loadSession, fmt } from '../../utils/store'

const subject = ref('物理')
const scoreInput = ref('600')
const data = ref(null)
const batchLines = ref([])
const eqRank = ref(null)

const undergradDiffText = computed(() => {
  if (!data.value || !batchLines.value.length) return ''
  const ug = batchLines.value.find((b) => b.batch_name === '本科批')
  if (!ug) return ''
  const diff = data.value.score - ug.score
  return diff >= 0 ? `超本科线 +${diff}分` : `距本科线 -${Math.abs(diff)}分`
})

async function query() {
  const s = Number(scoreInput.value)
  if (!/^\d+$/.test(String(scoreInput.value)) || s < 0 || s > 750) {
    return notice('请输入 0–750 之间的整数分数')
  }
  const params = [
    'year=2025',
    'first_subject=' + encodeURIComponent(subject.value),
    'score=' + s,
    'span=10'
  ]
  if (activeProfile().reselect_subjects?.length === 2) {
    for (const sub of activeProfile().reselect_subjects) {
      params.push('reselect_subjects=' + encodeURIComponent(sub))
    }
  }
  const [rangeRes, linesRes] = await Promise.all([
    request('/score-rank/range?' + params.join('&'), 'GET', undefined, ''),
    request('/batch-line?year=2025&first_subject=' + encodeURIComponent(subject.value), 'GET', undefined, '', { silent: true }).catch(() => [])
  ])
  data.value = rangeRes
  batchLines.value = Array.isArray(linesRes) ? linesRes : []
  if (rangeRes?.rank) {
    eqRank.value = await request(
      `/equivalent-rank?source_year=2025&target_year=2024&first_subject=${encodeURIComponent(subject.value)}&rank=${rangeRes.rank}`,
      'GET',
      undefined,
      '',
      { silent: true }
    ).catch(() => null)
  }
}

onShow(async () => {
  await loadSession()
  const user = activeProfile()
  if (user) {
    subject.value = user.first_subject
    scoreInput.value = String(user.score)
  }
  await query()
})
</script>
<style scoped>
.highlight {
  background: linear-gradient(135deg, #16448c, #2563eb);
  color: white;
}
.highlight .sub {
  color: #dbeafe;
}
.diff-chip {
  font-size: 12px;
  background: rgba(255, 255, 255, 0.2);
  color: #fff;
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: 600;
}
.big {
  font-size: 28px;
  font-weight: 800;
}
.line-grid {
  display: flex;
  gap: 8px;
}
.line-box {
  flex: 1;
  background: #f6f8fb;
  border-radius: 10px;
  padding: 10px 6px;
  text-align: center;
}
.line-score {
  font-size: 18px;
  color: #1d4ed8;
  margin: 3px 0;
}
.eq-box {
  margin-top: 8px;
  padding: 10px;
  background: #f8fafc;
  border-radius: 10px;
}
.sim-row,
.pt-row {
  padding: 8px 6px;
  border-bottom: 1px solid #eef2f6;
}
.current {
  background: #eff6ff;
  border-radius: 6px;
}
</style>
