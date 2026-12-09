# 安徽 3+1+2 高考志愿填报与规划师协同系统 (anhui-gaokao-system)

面向安徽省新高考（3+1+2 院校专业组模式）的志愿填报与规划师协同系统。采用“确定性规则引擎 + 真实投档数据库 + Qwen RAG 智能解读”架构，规避大模型直接报分的幻觉风险。

## 技术栈
- **后端**：Python 3.10+ / FastAPI / SQLAlchemy 2.0 / Pydantic v2 / Pandas (ETL)
- **数据库**：本地开发默认零配置 SQLite (`anhui_gaokao.db`)；生产环境通过 `.env` 的 `DATABASE_URL` 一键切换 MySQL 8.0
- **C端小程序**：Uni-app (Vue 3 + Vite)，支持编译微信小程序及浏览器 H5 预览
- **B端规划师后台**：Vue 3 + Vite + Element Plus (Phase 2)
- **AI 能力**：通义千问 Qwen API (OpenAI 兼容接口)，未配置 `QWEN_API_KEY` 时自动降级为结构化 Mock 报告，保证本地无 Key 也能完整演示

## 目录结构
```text
anhui-gaokao-system/
├── README.md
├── PRD.md
├── API_AND_DB_SPEC.md
├── .env.example
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── api/
│   │   └── services/
│   ├── etl/
│   │   ├── generate_mock_data.py
│   │   └── import_excel.py
│   └── tests/
├── miniapp/                  # Uni-app C端小程序 (Sprint 3)
└── admin-web/                # Vue 3 B端后台 (Sprint 4)
```

## 本地运行方式（完成对应 Sprint 后生效）
1. 后端：进入 `backend`，激活 `.venv`，运行 `uvicorn app.main:app --reload --port 8000`，访问 `http://127.0.0.1:8000/docs`
2. 测试：在 `backend` 下运行 `pytest`

## Sprint 1 初始化（Windows PowerShell）

在项目根目录执行以下命令。虚拟环境已创建时，从建表和数据生成命令开始即可。

```powershell
Set-Location backend
python -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r requirements.txt
& ./.venv/Scripts/python.exe -m etl.generate_mock_data
& ./.venv/Scripts/python.exe -m etl.import_excel
& ./.venv/Scripts/python.exe -m etl.verify_database
& ./.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

- 无需创建 `.env` 即可使用 SQLite，数据库位于 `backend/anhui_gaokao.db`。需要配置时，从根目录的 `.env.example` 复制为 `.env`。
- 连接已创建的 MySQL 8.0 数据库时，将 `DATABASE_URL` 设为 `mysql+pymysql://用户名:密码@主机:3306/数据库名?charset=utf8mb4`。导入其他专业组 Excel 时使用 `python -m etl.import_excel "文件路径.xlsx" --no-demo`，首个工作表应使用样本工作簿的表头。
- 仿真工作簿使用真实高校名称。院校和专业组代码、专业及选科组合、投档分数和位次、招生计划、学费及风险提示均为演示数据，供开发和测试使用。

## Sprint 3 前端联调

从项目根目录打开两个 PowerShell 窗口。后端使用 Sprint 1 已初始化的 SQLite 数据。

**窗口一 · FastAPI**

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

接口文档位于 http://127.0.0.1:8000/docs 。

**窗口二 · Uni-app H5**

```powershell
cd miniapp
npm ci
npm run dev:h5
```

浏览器打开 http://127.0.0.1:5173/ 。H5 生产包通过 `npm run build:h5` 生成至 `dist/build/h5`。

**微信开发者工具**

在 `miniapp` 运行 `npm run build:mp-weixin`，在微信开发者工具中选择「导入项目」，选择 `miniapp/dist/build/mp-weixin` 并填写自己的小程序 AppID（本地模拟器也可使用测试号）。本地联调在「详情 → 本地设置」中开启不校验合法域名。模拟器默认连接 `http://127.0.0.1:8000/api`。

真机上的 127.0.0.1 指向手机自身。局域网调试时，将后端监听地址设为 `0.0.0.0`，在构建前设置 `$env:VITE_API_BASE_URL='http://电脑局域网IP:8000/api'` 并重新编译。发布时使用已配置为小程序 request 合法域名的 HTTPS 地址。

工作台、志愿表与院校对比共享当前方案。已选对比组和激活方案 ID 保存在当前设备，方案明细、批注和诊断报告保存到后端。微信端重命名通过 `POST /api/plans/{plan_id}/rename` 复用 H5 PATCH 接口的同一处理函数。
