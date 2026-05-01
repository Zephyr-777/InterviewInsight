# InterviewInsight

《实习真实面经》是一个数据驱动的面经展示与分析原型：采集导入脚本负责清洗结构化，FastAPI 提供查询接口，前端只负责筛选、统计和详情展示。
<img width="1634" height="857" alt="截屏2026-05-01 19 04 15" src="https://github.com/user-attachments/assets/6344c2eb-6f86-4ac5-bce9-48f23a58b9be" />
<img width="1671" height="852" alt="截屏2026-05-01 19 04 38" src="https://github.com/user-attachments/assets/fd104ebe-442f-4d7c-bdd4-91a338de2466" />

## 当前实现


- `GET /api/interviews`：面经列表，支持公司类型、岗位方向、难度、标签、排序和分页。
- `GET /api/interviews/{id}`：面经详情。
- `GET /api/tags`：技术标签。
- `GET /api/statistics`：统计卡片、热门技术点和高频问题。
- `backend/scripts/import_xhs_notes.py`：读取合规导出的 JSON/CSV，过滤广告、短内容和非面试内容，提取公司、岗位、轮次、问题、技能、难度和总结。

## 运行

```bash
python3 -m backend.scripts.seed_database
uvicorn backend.app.main:app --reload --port 8000
```

打开：

```text
http://127.0.0.1:8000
```

## 导入真实数据

先准备 JSON 或 CSV，字段建议包含：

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

执行：

```bash
python3 backend/scripts/import_xhs_notes.py data/raw/xhs_notes.json --load-db
```

说明：本项目没有实现绕过登录、验证码或平台访问控制的抓取逻辑。真实小红书数据应来自你有权限访问和使用的导出结果、人工整理数据，或平台允许的接口/合作数据源。
