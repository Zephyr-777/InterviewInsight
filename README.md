# InterviewInsight

InterviewInsight 是一个面向实习与校招准备的真实面经分析系统。它把结构化面经、AI 题库、高频问题聚合和 MiMo v2.5 面试答疑放在同一个网页里，帮助候选人从“刷帖子”转成“按考点复习”。

## Screenshots

### 面经库

![面经库](docs/screenshots/01-interview-list.png)

### 高频问题与 MiMo 考点提取

![高频问题](docs/screenshots/02-frequent-questions.png)

### 面试宝典

![面试宝典](docs/screenshots/03-question-bank.png)

### GitHub Preview Attachments

<img width="1634" height="857" alt="系统预览 1" src="https://github.com/user-attachments/assets/6344c2eb-6f86-4ac5-bce9-48f23a58b9be" />

<img width="1671" height="852" alt="系统预览 2" src="https://github.com/user-attachments/assets/fd104ebe-442f-4d7c-bdd4-91a338de2466" />

## Features

- **真实面经库**：按公司类型、岗位方向、难度、来源、技术标签筛选面经。
- **高频问题聚合**：不再只做逐字计数，而是按主题簇合并相近问题，再结合出现次数、覆盖公司数、岗位覆盖和热度排序。
- **关键词考点提取**：在高频问题页输入 `Transformer`、`RAG`、`Agent` 等关键词，MiMo 会基于数据库提取专项高频考点和复习路线。
- **面试宝典**：接入 `AI Interview Guide 完整面试题库`，按 Level、模块、难度和标签浏览题目。
- **MiMo v2.5 答疑助手**：点击任意面试题旁的“问 MiMo”，会结合本地面经数据库生成结构化答案。
- **数据库增强回答**：后端会先检索相关面经，再把上下文交给模型，避免纯泛化回答。

## Tech Stack

- Backend: FastAPI + SQLite
- Frontend: Vanilla HTML / CSS / JavaScript
- LLM: MiMo v2.5 Token Plan, Anthropic-compatible API
- Data: structured JSON + SQLite seed database

## Project Structure

```text
InterviewInsight/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI API, 高频问题聚合, MiMo 代理
│   │   └── db.py            # SQLite 初始化与数据转换
│   └── scripts/             # 数据导入与 seed 脚本
├── data/
│   ├── cleaned/             # 清洗后的面经和题库数据
│   ├── raw/                 # 原始样例数据
│   └── interviews.db        # 本地 SQLite 数据库
├── docs/screenshots/        # README 截图
├── frontend/
│   ├── index.html
│   ├── app.js
│   └── styles.css
├── .env.example
└── requirements.txt
```

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 -m backend.scripts.seed_database
uvicorn backend.app.main:app --reload --port 8001
```

打开：

```text
http://127.0.0.1:8001
```

## MiMo Configuration

复制 `.env.example` 为 `.env`，填入自己的 Token Plan API key。

```bash
cp .env.example .env
```

示例：

```env
MIMO_API_STYLE=anthropic
MIMO_API_BASE=https://token-plan-cn.xiaomimimo.com/anthropic
MIMO_MODEL=mimo-v2.5
MIMO_API_KEY=replace-with-your-api-key
```

`.env` 已被 `.gitignore` 忽略，请不要把真实 API key 提交到仓库。

## API Overview

- `GET /api/interviews`：面经列表，支持筛选、关键词搜索、排序和分页。
- `GET /api/interviews/{id}`：面经详情。
- `GET /api/tags`：技术标签统计。
- `GET /api/statistics`：统计卡片、热门技术点和高频问题摘要。
- `GET /api/frequent-questions`：高频问题主题簇列表。
- `GET /api/question-bank`：面试宝典题库。
- `GET /api/llm/frequent-points?keyword=Transformer`：基于关键词生成 MiMo 高频考点。
- `POST /api/llm/chat`：结合数据库上下文进行 MiMo 面试问答。

## Import Data

准备 JSON 或 CSV，建议包含：

```json
{
  "title": "标题",
  "content": "正文内容",
  "publish_time": "发布时间",
  "likes": 0,
  "collections": 0,
  "source_url": "来源链接"
}
```

导入：

```bash
python3 backend/scripts/import_xhs_notes.py data/raw/xhs_notes.json --load-db
```

本项目不包含绕过登录、验证码或平台访问控制的抓取逻辑。真实数据应来自你有权限使用的导出结果、人工整理数据，或平台允许的接口。

## Notes

- `data/interviews.db` 会随本地数据变化更新。
- README 中的截图来自本地运行的 `http://127.0.0.1:8001`。
- 如果 MiMo 调用失败，检查 `.env` 中的 `MIMO_API_BASE`、`MIMO_MODEL` 和 `MIMO_API_KEY` 是否匹配你的 Token Plan。
