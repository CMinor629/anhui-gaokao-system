<script>
export default {}
</script>
<style>
page,
uni-page-body {
  background: #f5f7fa;
  color: #192e47;
  font:
    14px/1.5 -apple-system,
    BlinkMacSystemFont,
    'Microsoft YaHei',
    sans-serif;
}
.page {
  padding: 16px 15px 95px;
  box-sizing: border-box;
  max-width: 960px;
  margin: auto;
}
@media (min-width: 768px) {
  .page,
  .fixed {
    max-width: 960px;
  }
  .page {
    padding: 24px 28px 110px;
  }
  .card,
  .panel {
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
  }
}
.card,
.panel {
  background: white;
  border: 1px solid #e0e6ed;
  border-radius: 14px;
  padding: 15px;
  margin-bottom: 12px;
}
.row,
.actions,
.chips,
.between {
  display: flex;
  align-items: center;
  gap: 7px;
}
.between {
  justify-content: space-between;
}
.actions,
.chips {
  flex-wrap: wrap;
}
.title {
  font-size: 20px;
  font-weight: 750;
  letter-spacing: -0.6px;
}
.sub,
.muted {
  font-size: 12px;
  color: #475569;
}
.section {
  margin: 17px 0 9px;
  font-size: 16px;
  font-weight: 700;
}
.btn,
.chip,
.link,
.primary,
.small {
  font: inherit;
  line-height: 1.4;
  padding: 8px 12px;
  min-height: 44px;
  margin: 0;
  border: 0;
  border-radius: 7px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
}
.btn:after,
.chip:after,
.link:after,
.primary:after,
.small:after {
  border: none;
}
.btn,
.chip,
.small {
  background: #edf2f8;
  color: #314861;
}
.chip,
.small {
  padding: 6px 10px;
  min-height: 36px;
  font-size: 12px;
}
.op-btn,
.close-x {
  min-width: 44px;
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
.on,
.steady {
  color: #2563eb;
  background: #e8efff;
}
.primary {
  background: #2563eb;
  color: white;
}
.link {
  background: transparent;
  color: #2563eb;
  padding: 5px;
  font-size: 13px;
}
.danger {
  color: #b83838;
}
.rush {
  color: #b52c30;
  background: #fff0ef;
  border-left: 3px solid #ef4444;
}
.safe {
  color: #087455;
  background: #e8f8f2;
  border-left: 3px solid #10b981;
}
.badge {
  padding: 3px 7px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 650;
}
.number {
  font-variant-numeric: tabular-nums;
  font-weight: 700;
}
.facts {
  display: flex;
  background: #f6f8fb;
  border-radius: 8px;
  margin: 11px 0;
  padding: 9px 0;
}
.fact {
  flex: 1;
  text-align: center;
}
.fact + .fact {
  border-left: 1px solid #dde4ed;
}
.fact .number {
  font-size: 18px;
}
.actions {
  margin-top: 10px;
}
.actions .primary {
  margin-left: auto;
}
.field {
  border: 1px solid #d7dfe8;
  background: #f8fafc;
  border-radius: 8px;
  height: 38px;
  padding: 0 10px;
  margin: 8px 0;
  box-sizing: border-box;
}
.overlay {
  position: fixed;
  inset: 0;
  background: rgba(12, 25, 44, 0.48);
  z-index: 1000;
  display: flex;
  align-items: center;
  justify-content: center;
}
.dialog {
  width: 82%;
  max-width: 380px;
  max-height: 80vh;
  overflow-y: auto;
  background: white;
  padding: 20px;
  border-radius: 16px;
}
.warning {
  border-left: 3px solid #c6d2e3;
  padding: 8px 10px;
  background: #f5f7fb;
  margin: 6px 0;
}
.high {
  border-color: #ef4444;
  background: #fff2f2;
}
.medium {
  border-color: #d99538;
  background: #fff8e9;
}
.report {
  white-space: pre-wrap;
  line-height: 1.8;
}
.fixed {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  max-width: 960px;
  margin: auto;
  box-sizing: border-box;
  background: white;
  padding: 12px 16px calc(12px + env(safe-area-inset-bottom));
  z-index: 4;
}
.empty {
  text-align: center;
  color: #475569;
  padding: 24px 8px;
}
.sep {
  border-top: 1px solid #e6ebf1;
  margin-top: 12px;
  padding-top: 10px;
}
.disclaimer-bar {
  background: #fffbeb;
  border: 1px solid #fde68a;
  color: #92400e;
  border-radius: 10px;
  padding: 8px 11px;
  font-size: 12px;
  line-height: 1.55;
  margin-bottom: 12px;
}
.prob-pill {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 8px;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.prob-high {
  background: #e8f8f2;
  color: #087455;
}
.prob-mid {
  background: #e8efff;
  color: #1d4ed8;
}
.prob-low {
  background: #fff0ef;
  color: #b52c30;
}
.info-icon {
  font-size: 12px;
  opacity: 0.78;
}
.campus-tag {
  display: inline-block;
  margin-left: 5px;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  background: #ede9fe;
  color: #5b21b6;
  vertical-align: middle;
}
.batch-tag {
  display: inline-block;
  margin-left: 5px;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  background: #e0f2fe;
  color: #0369a1;
  vertical-align: middle;
}
.gap-pill {
  font-size: 12px;
  color: #475569;
  background: #f1f5f9;
  padding: 2px 6px;
  border-radius: 4px;
}
.card {
  box-shadow: 0 2px 8px rgba(23, 57, 89, 0.04);
}
/* #ifdef H5 */
html, body, uni-page-wrapper {
  background: #f4f7fb;
}
@media (min-width: 980px) {
  uni-tabbar, uni-page-head { display: none !important; }
  uni-page-wrapper { --window-bottom: 0px; --window-top: 0px; }
  .page { width: 92%; max-width: 1180px; padding: 26px 0 110px; }
  .card, .panel { border-color: #e7edf5; padding: 22px; margin-bottom: 18px; }
  .title { font-size: 24px; }
  .section { font-size: 19px; }
  .chip, .small, .sub, .link { font-size: 14px; }
  .field { height: 44px; background: #fff; }
  .chip:hover, .btn:hover, .small:hover { background: #dfebff; color: #1457d8; }
  .primary:hover { background: #174dcc; }
  .fixed { max-width: 1180px; border-top: 1px solid #e7edf5; }
  .catalog { display: grid; gap: 16px; grid-template-columns: repeat(2,minmax(0,1fr)); align-items:start; margin-bottom: 20px; }
  .catalog .card { cursor: pointer; margin: 0; }
  .catalog .card:hover { border-color: #a8c8fd; }
  .site-auth .page { max-width: 510px; }
  .site-mine .page, .site-assistant .page, .site-detail .page, .site-detail .fixed { max-width: 900px; }
}
uni-tabbar .uni-tabbar__label {
  font-size: 12px !important;
}
/* #endif */
</style>
