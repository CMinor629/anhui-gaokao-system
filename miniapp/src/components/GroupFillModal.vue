<template>
  <view v-if="modal.visible && modal.group" class="fill-mask" @tap.self="closeFillModal">
    <view class="fill-sheet">
      <view class="sheet-head">
        <view class="between">
          <view class="row" style="flex-wrap: wrap; gap: 6px">
            <text class="sheet-title">{{ modal.group.school_name }}</text>
            <text class="sub">{{ modal.group.group_code }}组</text>
            <text v-if="modal.group.campus" class="campus-tag">{{ modal.group.campus }}</text>
            <text class="rule-pill">{{ modal.group.major_rule || '分数优先' }}</text>
          </view>
          <text class="close-x" @tap="closeFillModal">✕</text>
        </view>
        <view class="sub" style="margin-top: 4px">填入「{{state.plan?.plan_name}}」 · {{modal.group.batch}} {{modal.group.batch_sub_type || ''}}</view>
        <view class="sub" style="margin-top: 4px">
          {{ modal.group.province }} · {{ modal.group.city }}　2025 最低 {{ modal.group.min_score }} 分 /
          位次 {{ fmt(modal.group.min_rank) }}　选科：{{ modal.group.first_subject }}/{{ modal.group.reselect_req }}
        </view>
        <view
          v-if="modal.group.major_rule === '志愿优先'"
          class="rule-tip warn"
        >
          ⚠ 该组实行「志愿优先（专业清）」，第 1 专业志愿权重最高，请优先把最心仪或最稳的专业排在第 1 位。
        </view>
        <view v-else class="rule-tip">
          请按志愿先后顺序逐个勾选组内专业（最多 6 个），第 1 个勾选的即为「专业1」。
        </view>
      </view>

      <!-- 已选专业 1-6 顺序条 -->
      <view v-if="modal.selected.length" class="picked-bar">
        <view class="between" style="margin-bottom: 4px">
          <text class="sub" style="font-weight: 600">已排专业顺序（{{ modal.selected.length }} / 6）</text>
          <text class="link" @tap="clearAll">清空重选</text>
        </view>
        <view class="picked-list">
          <view v-for="(mName, idx) in modal.selected" :key="mName" class="picked-row">
            <view class="row" style="flex: 1; min-width: 0">
              <text class="slot-idx">专业{{ idx + 1 }}</text>
              <text class="picked-name">{{ mName }}</text>
            </view>
            <view class="row">
              <button class="op-btn" :disabled="idx === 0" @tap="moveUp(idx)">↑</button>
              <button class="op-btn" :disabled="idx === modal.selected.length - 1" @tap="moveDown(idx)">↓</button>
              <button class="op-btn del" @tap="unpick(mName)">×</button>
            </view>
          </view>
        </view>
      </view>

      <!-- 组内专业逐个勾选列表 -->
      <view class="between" style="margin: 10px 0 4px">
        <text class="sub" style="font-weight: 600">
          组内全部专业（共 {{ modal.group.majors_json?.length || 0 }} 个，点击勾选）
        </text>
        <text class="link" @tap="pickTopSix">一键选前6个</text>
      </view>
      <scroll-view scroll-y class="major-list">
        <view
          v-for="m in modal.group.majors_json || []"
          :key="m.name"
          class="major-row"
          :class="{ checked: modal.selected.includes(m.name) }"
          @tap="toggleMajor(m.name)"
        >
          <view class="check-box" :class="{ on: modal.selected.includes(m.name) }">
            {{ modal.selected.includes(m.name) ? modal.selected.indexOf(m.name) + 1 : '' }}
          </view>
          <view class="major-info">
            <view class="between">
              <text class="major-name">{{ m.name }}</text>
              <text v-if="m.tuition != null" class="sub">{{ fmt(m.tuition) }}元/年</text>
            </view>
            <view class="sub" style="margin-top: 2px">
              <text v-if="m.min_score">最低 {{ m.min_score }} 分</text>
              <text v-if="m.min_rank"> · 位次 {{ fmt(m.min_rank) }}</text>
              <text v-if="m.plan_count"> · 计划 {{ m.plan_count }} 人</text>
            </view>
            <view v-if="m.only_volunteers || m.remark" class="major-warn">
              ⚠ {{ m.remark || '只招有专业志愿考生（不接受调剂）' }}
            </view>
          </view>
        </view>
      </scroll-view>

      <!-- 专业服从调剂 + 规划师批注 -->
      <view class="obey-row">
        <text class="obey-label">是否服从组内专业调剂</text>
        <text v-if="modal.group.allow_obey_adjustment === false" class="lock-tag">
          官方规则：本组不设专业服从
        </text>
        <button
          v-else
          class="obey-btn"
          :class="modal.obey ? 'yes' : 'no'"
          @tap="modal.obey = !modal.obey"
        >
          {{ modal.obey ? '✓ 服从调剂（推荐）' : '✕ 不服从（高退档风险）' }}
        </button>
      </view>

      <input
        class="comment-input"
        v-model="modal.comment"
        maxlength="200"
        placeholder="规划师批注（选填，如：优先冲计算机，不接受转冷门）"
      />

      <view class="sheet-actions">
        <button class="btn" @tap="closeFillModal">取消</button>
        <button
          class="primary confirm-btn"
          :disabled="modal.submitting"
          @tap="submitFillModal"
        >
          {{ modal.submitting ? '正在加入...' : confirmLabel }}
        </button>
      </view>
    </view>
  </view>
</template>

<script setup>
import { computed } from 'vue'
import {
  state,
  closeFillModal,
  submitFillModal,
  fmt
} from '../utils/store'
import { notice } from '../utils/request'

const modal = state.fillModal

const confirmLabel = computed(() => {
  const nextNo = (state.plan?.items?.length || 0) + 1
  return `确认加入第 ${nextNo} 志愿（已选 ${modal.selected.length}/6 专业）`
})

function toggleMajor(name) {
  if (modal.selected.includes(name)) {
    modal.selected = modal.selected.filter((x) => x !== name)
  } else if (modal.selected.length < 6) {
    modal.selected = [...modal.selected, name]
  } else {
    notice('每个专业组最多填报 6 个专业志愿')
  }
}

function unpick(name) {
  modal.selected = modal.selected.filter((x) => x !== name)
}

function moveUp(idx) {
  if (idx <= 0) return
  const arr = [...modal.selected]
  ;[arr[idx - 1], arr[idx]] = [arr[idx], arr[idx - 1]]
  modal.selected = arr
}

function moveDown(idx) {
  if (idx >= modal.selected.length - 1) return
  const arr = [...modal.selected]
  ;[arr[idx], arr[idx + 1]] = [arr[idx + 1], arr[idx]]
  modal.selected = arr
}

function pickTopSix() {
  const list = (modal.group?.majors_json || []).slice(0, 6).map((m) => m.name)
  modal.selected = list
}

function clearAll() {
  modal.selected = []
}
</script>

<style scoped>
.fill-mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.55);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 999;
}
.fill-sheet {
  width: 100%;
  max-width: 680px;
  max-height: 88vh;
  background: #ffffff;
  border-radius: 18px 18px 0 0;
  padding: 16px 16px 20px;
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  overflow-y: auto;
}
.sheet-title {
  font-size: 17px;
  font-weight: 700;
  color: #0f172a;
}
.close-x {
  font-size: 18px;
  color: #64748b;
  padding: 2px 6px;
}
.rule-pill {
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 4px;
  background: #eff6ff;
  color: #1d4ed8;
  font-weight: 600;
}
.rule-tip {
  margin-top: 8px;
  padding: 6px 10px;
  border-radius: 8px;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
}
.rule-tip.warn {
  background: #fef3c7;
  color: #92400e;
  font-weight: 600;
}
.picked-bar {
  margin-top: 10px;
  padding: 8px 10px;
  border-radius: 10px;
  background: #f0f9ff;
  border: 1px solid #bae6fd;
}
.picked-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.picked-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}
.slot-idx {
  font-size: 12px;
  font-weight: 700;
  color: #1d4ed8;
  background: #dbeafe;
  padding: 1px 6px;
  border-radius: 4px;
  flex-shrink: 0;
}
.picked-name {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  margin-left: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.op-btn {
  padding: 1px 7px;
  font-size: 12px;
  line-height: 1.4;
  border-radius: 4px;
  background: #e2e8f0;
  color: #0f172a;
  margin-left: 4px;
}
.op-btn.del {
  background: #fee2e2;
  color: #b91c1c;
}
.major-list {
  max-height: 250px;
}
.major-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 9px 10px;
  border-radius: 10px;
  border: 1px solid #e2e8f0;
  background: #ffffff;
  margin-bottom: 7px;
}
.major-row.checked {
  border-color: #3b82f6;
  background: #eff6ff;
}
.check-box {
  width: 22px;
  height: 22px;
  border-radius: 6px;
  border: 1.5px solid #cbd5e1;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 12px;
  font-weight: 700;
  color: #ffffff;
  flex-shrink: 0;
  margin-top: 2px;
}
.check-box.on {
  background: #2563eb;
  border-color: #2563eb;
}
.major-info {
  flex: 1;
  min-width: 0;
}
.major-name {
  font-size: 14px;
  font-weight: 600;
  color: #0f172a;
}
.major-warn {
  margin-top: 3px;
  font-size: 12px;
  color: #b45309;
  font-weight: 600;
}
.obey-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid #f1f5f9;
}
.obey-label {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.lock-tag {
  font-size: 12px;
  padding: 4px 8px;
  border-radius: 6px;
  background: #e2e8f0;
  color: #475569;
}
.obey-btn {
  padding: 5px 10px;
  font-size: 12px;
  border-radius: 8px;
  font-weight: 600;
}
.obey-btn.yes {
  background: #dcfce7;
  color: #166534;
}
.obey-btn.no {
  background: #fee2e2;
  color: #991b1b;
}
.comment-input {
  margin-top: 10px;
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  font-size: 13px;
}
.sheet-actions {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}
.confirm-btn {
  flex: 1;
}
</style>
