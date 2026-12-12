// Each destination uses its own URL and independent filter state.
export const sections = [
  { key: 'early', label: '提前批', batches: ['本科提前批', '高职专科提前批'] },
  { key: 'regular', label: '普通批', batches: ['本科批', '专项计划'] },
  { key: 'vocational', label: '专科批', batches: ['高职专科批'] }
]

export function sectionFor(batch) {
  return sections.find((s) => s.batches.includes(batch)) || sections[1]
}

export function batchUrl(batch) {
  return '/pages/recommend/index?batch_type=' + encodeURIComponent(batch)
}

export function batchName(batch, sub) {
  return [batch, sub].filter(Boolean).join(' · ')
}

// Keep selections only while the app is open, separately for each profile.
const drafts = new Map()
export function filtersFor(user, batch, defaults) {
  const key = [
    user.id || 'guest',
    user.year,
    user.first_subject,
    ...user.reselect_subjects,
    user.rank,
    batch
  ].join(':')
  if (!drafts.has(key)) drafts.set(key, defaults)
  return drafts.get(key)
}

export function clearDrafts() {
  drafts.clear()
}
