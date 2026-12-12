<template>
  <view class="filter-box">
    <view class="head-row">
      <view class="section-title">筛选专业组</view>
      <view class="explain">同类满足任一项，跨类同时满足</view>
      <button class="jump" @tap="emit('results')">
        {{ loading ? '匹配中…' : '查看 ' + total + ' 组 ↓' }}
      </button>
      <button class="link reset" @tap="reset">重置筛选</button>
    </view>
    <view class="lookup">
      <input
        class="field"
        v-model="keyword"
        confirm-type="search"
        placeholder="输入学校或专业关键词"
        @input="delay"
        @confirm="search"
      />
      <button class="primary" @tap="search">搜索</button>
    </view>
    <template v-if="ready">
      <view class="facet">
        <view class="label">专业</view>
        <view class="choices">
          <button
            class="any"
            :class="{ picked: !f.major_names.length }"
            @tap="patch({ major_names: [] })"
          >
            不限
          </button>
          <button
            class="check"
            v-for="m in options.popular_majors.slice(0, 4)"
            :key="m"
            :class="{ picked: f.major_names.includes(m) }"
            @tap="toggle('major_names', m)"
          >
            {{ m }}
          </button>
          <button class="fold" @tap="open('major')">
            {{ panel === 'major' ? '收起专业 −' : '全部专业 +' }}
          </button>
        </view>
      </view>
      <view v-if="panel === 'major'" class="drawer">
        <input
          v-model="majorQuery"
          class="field"
          placeholder="在全部专业中查找，如 计算机"
        />
        <view v-if="!majorQuery.trim()" class="choices">
          <button
            v-for="cat in categories"
            :key="cat"
            class="any"
            :class="{ picked: cat === category }"
            @tap="chooseCategory(cat)"
          >
            {{ cat }}
          </button>
        </view>
        <view class="choices detail-options">
          <button
            v-for="m in majors.slice(0, limit)"
            :key="m"
            class="check"
            :class="{ picked: f.major_names.includes(m) }"
            @tap="toggle('major_names', m)"
          >
            {{ m }}
          </button>
          <button v-if="majors.length > limit" class="fold" @tap="limit += 40">
            加载更多（余 {{ majors.length - limit }}）
          </button>
          <view v-if="!majors.length" class="sub">
            该批次和选科下未找到相关专业
          </view>
        </view>
      </view>
      <view class="facet">
        <view class="label">热门城市</view>
        <view class="choices">
          <button
            class="any"
            :class="{ picked: !f.locations.length && !f.region }"
            @tap="patch({ locations: [], region: '' })"
          >
            全国
          </button>
          <button
            class="check"
            v-for="loc in hot"
            :key="loc.key"
            :class="{ picked: loc.checked }"
            @tap="location(loc.province, loc.city)"
          >
            {{ loc.city || loc.province }}
          </button>
          <button class="fold" @tap="open('city')">
            {{ panel === 'city' ? '收起省市 −' : '按省选市 +' }}
          </button>
        </view>
      </view>
      <view v-if="panel === 'city'" class="drawer">
        <view class="choices">
          <button
            v-for="region in ['安徽省内', '长三角']"
            :key="region"
            class="any"
            :class="{ picked: f.region === region }"
            @tap="
              patch({
                region: f.region === region ? '' : region,
                locations: []
              })
            "
          >
            {{ region }}
          </button>
        </view>
        <view class="choices">
          <button
            class="any"
            v-for="p in options.provinces"
            :key="p"
            :class="{ picked: province === p }"
            @tap="province = p"
          >
            {{ p }}
            <text v-if="chosenProvinces.includes(p)">✓</text>
          </button>
        </view>
        <view class="choices detail-options">
          <button
            class="check"
            :class="{ picked: whole }"
            @tap="location(province, '')"
          >
            {{ province }}全部
          </button>
          <button
            v-for="c in cities"
            :key="c"
            class="check"
            :class="{ picked: whole || chosenCities.includes(c) }"
            @tap="location(province, c)"
          >
            {{ c }}
          </button>
        </view>
      </view>
      <view v-for="row in rows" :key="row.key" class="facet">
        <view class="label">{{ row.label }}</view>
        <view class="choices">
          <button
            class="any"
            :class="{
              picked:
                !f[row.key].length &&
                !(row.key === 'admission_modes' && f.batch_sub_type)
            }"
            @tap="clearRow(row.key)"
          >
            不限
          </button>
          <button
            v-for="value in row.visible"
            :key="value"
            class="check"
            :class="{
              picked:
                f[row.key].includes(value) ||
                (row.key === 'admission_modes' && f.batch_sub_type === value)
            }"
            @tap="toggle(row.key, value)"
          >
            {{ value }}
          </button>
          <button class="fold" v-if="row.more" @tap="open(row.key)">
            {{ panel === row.key ? '收起 −' : '更多 +' }}
          </button>
        </view>
      </view>
      <view v-if="advanced">
        <view class="facet">
          <view class="label">年学费</view>
          <view class="choices">
            <button
              v-for="item in fees"
              :key="item.label"
              class="any"
              :class="{ picked: f.max_tuition === item.value }"
              @tap="patch({ max_tuition: item.value })"
            >
              {{ item.label }}
            </button>
          </view>
        </view>
        <view class="facet">
          <view class="label">排除风险</view>
          <view class="choices">
            <button
              v-for="risk in options.risk_tags"
              :key="risk"
              class="check"
              :class="{ picked: f.exclude_risk_tags.includes(risk) }"
              @tap="toggle('exclude_risk_tags', risk)"
            >
              {{ risk }}
            </button>
          </view>
        </view>
        <view class="facet">
          <view class="label">排除专业</view>
          <input
            class="field exclude"
            v-model="exclude"
            placeholder="多个词用空格分隔"
            @input="delay"
            @confirm="search"
          />
        </view>
      </view>
      <view class="summary">
        <view v-if="!selected.length" class="sub">已按你的选科匹配</view>
        <button
          class="removable"
          v-for="(s, i) in selected"
          :key="i"
          @tap="remove(i)"
        >
          {{ s.label }} ×
        </button>
        <button class="fold advanced" @tap="advanced = !advanced">
          {{ advanced ? '收起高级筛选 −' : '学费与风险 +' }}
        </button>
      </view>
    </template>
    <view v-else class="empty">正在加载本批次筛选项…</view>
  </view>
</template>
<script setup>
import { ref, computed, onUnmounted, watch } from 'vue'
const props = defineProps({
  f: Object,
  options: Object,
  total: Number,
  loading: Boolean
})
const emit = defineEmits(['change', 'reset', 'results'])
const ready = computed(() => !!props.options?.hot_cities)
const panel = ref('')
const category = ref('热门专业')
const majorQuery = ref('')
const limit = ref(32)
const advanced = ref(false)
const keyword = ref(props.f.keyword)
const exclude = ref(props.f.exclude_keyword)
const fees = [
  { label: '不限', value: null },
  ...[8000, 15000, 30000].map((value) => ({
    value,
    label: '≤ ' + value + ' 元'
  }))
]
const fields = [
  { key: 'admission_modes', label: '招生模式', count: 5 },
  { key: 'school_levels', label: '院校层次', count: 6 },
  { key: 'school_types', label: '办学性质', count: 3 }
]
const rows = computed(() =>
  fields
    .map((row) => {
      const values = props.options?.[row.key] || []
      return {
        ...row,
        more: values.length > row.count,
        visible: panel.value === row.key ? values : values.slice(0, row.count)
      }
    })
    .filter((r) => r.visible.length)
)
const categories = computed(() => [
  '热门专业',
  ...Object.keys(props.options.majors_by_category)
])
const majors = computed(() => {
  const all = props.options.majors_by_category
  const q = majorQuery.value.trim().toLowerCase()
  if (q)
    return Object.values(all)
      .flat()
      .filter((name) => name.toLowerCase().includes(q))
  return all[category.value] || props.options.popular_majors
})
function chooseCategory(value) {
  category.value = value
  limit.value = 32
}
watch(majorQuery, () => {
  limit.value = 32
})
const province = ref('')
watch(
  () => props.options,
  (options) => {
    if (options?.provinces && !options.provinces.includes(province.value))
      province.value = options.provinces[0] || ''
  },
  { immediate: true }
)
const cities = computed(
  () => props.options.cities_by_province[province.value] || []
)
const chosenProvinces = computed(() =>
  props.f.locations.map((item) => item.province)
)
const chosenCities = computed(() =>
  props.f.locations
    .filter((item) => item.province === province.value)
    .map((item) => item.city)
)
const whole = computed(() => chosenCities.value.includes(''))
const hot = computed(() =>
  props.options.hot_cities.map((loc) => ({
    ...loc,
    key: loc.province + ':' + loc.city,
    checked: props.f.locations.some(
      (item) =>
        item.province === loc.province && (!item.city || item.city === loc.city)
    )
  }))
)
const selected = computed(() => {
  const f = props.f
  const list = []
  for (const key of [
    'keyword',
    'region',
    'batch_sub_type',
    'exclude_keyword',
    'max_tuition'
  ]) {
    if (f[key] !== '' && f[key] != null)
      list.push({
        key,
        label:
          key === 'max_tuition'
            ? '学费 ≤ ' + f[key]
            : key === 'exclude_keyword'
              ? '排除 ' + f[key]
              : f[key]
      })
  }
  for (const key of [
    'major_names',
    'locations',
    'admission_modes',
    'school_levels',
    'school_types',
    'exclude_risk_tags'
  ]) {
    f[key].forEach((value, index) =>
      list.push({
        key,
        index,
        label:
          key === 'locations'
            ? value.city
              ? value.province + ' · ' + value.city
              : value.province + '全部'
            : key === 'exclude_risk_tags'
              ? '排除 ' + value
              : value
      })
    )
  }
  return list
})
let timer
function open(name) {
  panel.value = panel.value === name ? '' : name
}
function patch(values) {
  clearTimeout(timer)
  emit('change', {
    keyword: keyword.value.trim(),
    exclude_keyword: exclude.value.trim(),
    ...values
  })
}
function search() {
  patch({})
}
function delay() {
  clearTimeout(timer)
  timer = setTimeout(search, 350)
}
onUnmounted(() => clearTimeout(timer))
function clearRow(key) {
  patch({ [key]: [] })
}
function toggle(key, value) {
  const list =
    key === 'admission_modes' && props.f.batch_sub_type
      ? [props.f.batch_sub_type]
      : props.f[key]
  patch({
    [key]: list.includes(value)
      ? list.filter((x) => x !== value)
      : [...list, value]
  })
}
function location(p, c) {
  if (!p) return
  const others = props.f.locations.filter((l) => l.province !== p)
  const current = props.f.locations.filter((l) => l.province === p)
  const all = current.some((l) => !l.city)
  let next = []
  if (!c) next = all ? [] : [{ province: p, city: '' }]
  else if (all)
    next = props.options.cities_by_province[p]
      .filter((x) => x !== c)
      .map((city) => ({ province: p, city }))
  else
    next = current.some((l) => l.city === c)
      ? current.filter((l) => l.city !== c)
      : [...current, { province: p, city: c }]
  patch({ region: '', locations: [...others, ...next] })
}
function remove(i) {
  const { key, index } = selected.value[i]
  if (key === 'keyword') keyword.value = ''
  if (key === 'exclude_keyword') exclude.value = ''
  patch({
    [key]:
      index != null
        ? props.f[key].filter((_, idx) => idx !== index)
        : key === 'max_tuition'
          ? null
          : ''
  })
}
function reset() {
  clearTimeout(timer)
  keyword.value = ''
  exclude.value = ''
  panel.value = ''
  majorQuery.value = ''
  category.value = '热门专业'
  advanced.value = false
  emit('reset')
}
</script>
<style scoped>
.jump {
  display: none;
}
.filter-box {
  background: white;
  border-radius: 16px;
  padding: 20px 24px 14px;
  box-shadow: 0 3px 15px #23416909;
  border: 1px solid #e5edf7;
}
.head-row,
.facet,
.choices,
.lookup,
.summary {
  display: flex;
  align-items: center;
}
.section-title {
  font-weight: 700;
  font-size: 19px;
}
.explain {
  margin-left: 16px;
  color: #657992;
  font-size: 13px;
}
.reset,
.advanced {
  margin-left: auto;
}
.lookup {
  gap: 10px;
  margin: 4px 0 7px;
}
.lookup .primary {
  padding: 8px 28px;
}
.lookup .field,
.exclude {
  flex: 1;
  min-width: 0;
}
.facet {
  align-items: flex-start;
  padding: 7px 0;
  gap: 12px;
}
.label {
  width: 78px;
  flex-shrink: 0;
  font-weight: 600;
  line-height: 30px;
  font-size: 15px;
}
.choices,
.summary {
  flex-wrap: wrap;
  gap: 6px 12px;
  min-width: 0;
}
.check,
.any,
.fold,
.removable {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  background: transparent;
  color: #364d6b;
  font-size: 14px;
  line-height: 1.4;
  min-height: 30px;
  margin: 0;
  padding: 4px 6px;
  border-radius: 6px;
  overflow: visible;
  text-align: left;
}
.check:after,
.any:after,
.fold:after,
.removable:after {
  border: none;
}
.check:before {
  content: '';
  width: 14px;
  height: 14px;
  box-sizing: border-box;
  border: 1px solid #b2c1d5;
  border-radius: 4px;
  flex-shrink: 0;
}
.check.picked:before {
  content: '✓';
  text-align: center;
  color: white;
  font-size: 11px;
  line-height: 12px;
  background: #2463eb;
  border-color: #2463eb;
}
.any {
  padding: 4px 10px;
}
.any.picked,
.removable {
  background: #eaf2ff;
}
.picked,
.removable,
.fold {
  color: #175bde;
}
.advanced {
  margin-left: auto;
}
.drawer {
  margin: 4px 0 6px 90px;
  background: #f6f9fe;
  border-radius: 12px;
  padding: 12px 14px;
}
.drawer .field {
  margin-top: 0;
}
.detail-options {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid #e1eafa;
  max-height: 210px;
  overflow-y: auto;
}
.summary {
  margin-top: 10px;
  padding-top: 12px;
  border-top: 1px solid #ebeff6;
}
.removable {
  font-size: 13px;
  padding: 5px 10px;
}
@media (min-width: 980px) {
  .check:hover,
  .any:hover,
  .fold:hover {
    color: #175bde;
    background: #f0f6ff;
  }
}
@media (max-width: 979px) {
  .filter-box {
    padding: 8px 14px 12px;
  }
  .head-row {
    position: sticky;
    top: var(--window-top, 0px);
    z-index: 5;
    background: white;
    gap: 6px;
  }
  .jump {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    line-height: 1.4;
    padding: 7px 8px;
    color: white;
    background: #215feb;
    font-size: 13px;
    margin: 0 0 0 auto;
    border-radius: 7px;
  }
  .jump:after {
    border: none;
  }
  .reset {
    margin-left: 0;
  }
  .section-title {
    white-space: nowrap;
  }
  .explain {
    display: none;
  }
  .section-title {
    font-size: 16px;
  }
  .lookup .primary {
    padding: 6px 15px;
    min-height: 38px;
  }
  .lookup .field,
  .exclude {
    font-size: 13px;
  }
  .facet {
    gap: 5px;
    border-top: 1px solid #edf2fa;
    padding: 6px 0;
  }
  .label {
    width: 58px;
    font-size: 13px;
    line-height: 32px;
  }
  .check,
  .any,
  .fold,
  .removable {
    font-size: 13px;
    padding: 4px;
    min-height: 32px;
    gap: 4px;
  }
  .choices,
  .summary {
    gap: 2px 6px;
  }
  .drawer {
    margin: 0;
    padding: 9px;
  }
  .summary .sub {
    font-size: 11px;
  }
}
</style>
