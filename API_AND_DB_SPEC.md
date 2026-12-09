# 数据库 Schema 与 REST API 契约

## 1. 数据库表设计（SQLAlchemy 2.0，兼容 SQLite 与 MySQL 8.0）
1. `score_rank`（安徽一分一段表）
   - `id` (PK), `year` (int), `first_subject` (str: 物理/历史), `score` (int), `rank` (int)
   - 联合索引：`(year, first_subject, score)`
2. `admission_groups`（安徽 3+1+2 院校专业组表）
   - `id` (PK), `year` (int), `first_subject` (str), `school_code` (str), `school_name` (str), `group_code` (str), `reselect_req` (str), `min_score` (int), `min_rank` (int), `plan_count` (int), `city` (str), `province` (str), `school_tags_json` (JSON list, 如 ["985","211","双一流"]), `majors_json` (JSON list of `{name, tuition}`), `risk_tags_json` (JSON list), `advisor_note` (str, 规划师经验标签), `history_ranks_json` (JSON list of `{year, min_score, min_rank}`)
   - 联合索引：`(year, first_subject, min_rank)`
3. `users`（用户表）
   - `id` (PK), `username` (str, unique), `openid` (str, nullable), `role` (str: student/advisor), `first_subject` (str), `reselect_subjects_json` (JSON list), `score` (int), `rank` (int), `created_at` (datetime)
4. `volunteer_plans`（志愿方案主表）
   - `id` (PK), `user_id` (FK -> users.id), `plan_name` (str), `status` (str: draft/submitted/reviewed), `ai_report` (text, nullable), `updated_at` (datetime)
5. `volunteer_plan_items`（志愿方案明细表）
   - `id` (PK), `plan_id` (FK -> volunteer_plans.id), `group_id` (FK -> admission_groups.id), `order_no` (int), `safety_factor` (float), `gradient_tag` (str), `advisor_comment` (str, nullable)

## 2. 核心 REST API 契约（所有响应字段统一使用 snake_case）
- `GET /api/health` -> `{"status": "ok"}`
- `GET /api/score-to-rank?year=2025&first_subject=物理&score=600` -> `{"score": 600, "rank": ...}`
- `POST /api/recommend`
  - 请求体：`{"first_subject": "物理", "reselect_subjects": ["化学", "生物"], "rank": 25000, "macro_gradient": "全部|冲|稳|保", "city": "", "school_tag": "", "keyword": "", "page": 1, "page_size": 20}`
  - 响应：`{"total": ..., "items": [{...group字段, "safety_factor": ..., "gradient_tag": ..., "macro_gradient": ...}]}`
- `GET /api/groups/{group_id}` -> 返回专业组完整详情
- `POST /api/groups/compare` -> 请求体 `{"group_ids": [1, 2, 3]}`，返回对比数组
- `GET /api/plans?user_id=1` / `POST /api/plans` / `GET /api/plans/{plan_id}`
- `POST /api/plans/{plan_id}/items` / `PUT /api/plans/{plan_id}/reorder` / `DELETE /api/plans/{plan_id}/items/{item_id}`
- `POST /api/plans/{plan_id}/risk-check` -> 返回 `{"health_score": 85, "summary": {...}, "warnings": [...]}`
- `POST /api/plans/{plan_id}/ai-diagnose` -> 返回 `{"mode": "qwen|mock", "report": "..."}`
