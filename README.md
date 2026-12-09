# 皖志愿 · 安徽 3+1+2 新高考志愿填报与内部志愿师协同系统

面向安徽省 3+1+2 新高考（物理/历史 + 院校专业组）构建的**内部志愿辅助决策与志愿师协同系统**。针对志愿填报业务中人工查表效率低、提前批/专项规则易漏查、跨年专业组代号变更难以对比等痛点，打通「全量真实数据底座 → 确定性规则与投档模拟引擎 → 官方政策 RAG 检索 → AI 排表助手 → 志愿师多考生协同工作台」完整闭环。

## 系统架构

```mermaid
flowchart LR
    C["C端小程序 / H5 (uni-app Vue3)"] --> API["FastAPI 后端服务"]
    B["B端志愿师工作台 (Vue3 + Element Plus)"] --> API
    API --> AUTH["鉴权与 RBAC (student / advisor)"]
    API --> REC["密度感知推荐 + 五级同分排序 + 投档模拟引擎"]
    API --> RAG["官方政策文档 RAG 检索 (BM25 + 领域词加权)"]
    API --> AI["AI 排表助手 (确定性规则引擎 + Qwen 增强)"]
    REC --> DB["SQLite WAL / MySQL 8 (2.5万+真实专业组)"]
    RAG --> KB["20份安徽官方政策切片库 (196 Chunks)"]
```

## 核心特性与工程亮点

1. **全量真实数据底座与多表联合 ETL**
   - 覆盖安徽省 **2024 + 2025 真实专业组投档线（15,768 组）** 与 **2026 招生计划（9,789 组）**，合计 **25,557 组**，含 76,270 条专业级真实最低分/位次与 16,090 组学费/招生计划，2025 组专业明细覆盖率 **99.9%**。
   - 解决安徽 2024→2025 省内专业组编码变更难题，通过精确代号 + 语义（院校/科类/批次/选科/专业重叠度与近邻位次）双层归并，实现 93.1% 专业组自动联动跨年真实位次走势。
   - 完整覆盖 5 大批次：普通本科批（45）、本科提前批（公安/军事/公费师范/优师/免费医学定向/农技定向/司法消防）、专项计划（国家/地方/高校专项）、专科提前批与高职专科批（45），并支持按年份版本化配置批次上限（如 2024 公安 1 组非平行 vs 2025 公安 20 组平行）。
2. **确定性规则与投档模拟引擎**
   - 显式实现安徽 3+1+2 **五级同分排序比较链**（总分 → 语数之和 → 语数最高单科 → 外语 → 首选 → 再选最高）。
   - 结合局部一分一段密度的冲/稳/保梯度划分、专业级录取概率与调剂去向评估、防倒挂自动排序与 Excel 志愿草表一键导出。
3. **官方政策文档 RAG + AI 志愿规划助手**
   - 离线解析 20 份安徽省官方招生政策文档（公安/军队体检标准、免费医学生定向协议、三个专项计划、优师专项、强基计划、港澳招生等），切分为 196 个知识块。
   - 内置轻量级 BM25 + 中文二元切片 + 领域词加权检索器，支持独立政策检索接口（`GET /api/policies/search`）并自动注入 AI 助手排表回复，给出带原文件出处的政策依据。
4. **内部志愿师多考生协同（RBAC）与安全加固**
   - `admin-web` 支持志愿师（`role=advisor`）一对多绑定与切换名下考生、查看/风险体检/批注/打经验标签及一键导出 Excel，未绑定账号严格返回 `403`。
   - 强制 Bearer Token 鉴权、CORS 按 `.env` 白名单隔离、生产环境密钥启动强校验与 `/docs` 关闭、登录滑动窗口防爆破限流、单事务写入、结构化 JSON 日志与 `X-Request-ID` 全链路追踪。

## 目录结构

```text
anhui-gaokao-system/
├── backend/                  # FastAPI + SQLAlchemy 2.0 + Pydantic v2
│   ├── app/
│   │   ├── api/routes.py     # 全量业务 / 政策 RAG / 志愿师 RBAC 路由
│   │   ├── models/           # ORM 模型（含 AdvisorStudentBinding）
│   │   ├── services/         # 推荐、模拟、风险体检、AI 助手、政策 RAG
│   │   └── database.py       # SQLite WAL / MySQL 8 兼容迁移
│   ├── etl/                  # 官方多表联合清洗与幂等入库脚本
│   ├── data/                 # 验证数据集、2026 一分一段、政策 RAG 知识库
│   └── tests/                # 35 条自动化测试（pytest）
├── miniapp/                  # C 端 uni-app (Vue 3) 小程序 / H5
├── admin-web/                # B 端内部志愿师协同工作台 (Vue 3 + Element Plus)
├── docker-compose.yml        # 一键容器编排（backend + admin-web）
└── .github/workflows/ci.yml  # GitHub Actions 自动单测与前端构建
```

## 快速启动

### 本地开发

```bash
# 1. 后端（默认端口 8000）
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2. C 端 H5（默认端口 5173）
cd miniapp
npm install && npm run dev:h5

# 3. B 端志愿师工作台（默认端口 5174）
cd admin-web
npm install && npm run dev
```

### Docker 一键启动

```bash
docker compose up --build
```

### 运行测试

```bash
cd backend
pytest -q
```
