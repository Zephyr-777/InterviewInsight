from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .db import ROOT_DIR, get_connection, initialize_database, row_to_dict


FRONTEND_DIR = ROOT_DIR / "frontend"
GUIDE_PATH = ROOT_DIR / "data" / "cleaned" / "ai_interview_guide_full.json"
SEARCH_FIELDS = (
    "title",
    "company",
    "company_type",
    "position",
    "position_type",
    "type",
    "interview_rounds",
    "source_platform",
    "publish_time",
    "difficulty",
    "summary",
    "raw_content",
    "structured_questions",
    "questions",
    "skills",
)
SEARCH_ALIASES = {
    "llm": ["大模型"],
    "rag": ["检索增强", "向量检索"],
    "agent": ["智能体"],
    "prompt": ["提示词"],
    "pm": ["产品经理"],
    "nlp": ["自然语言处理"],
    "cv": ["计算机视觉", "多模态"],
    "后端": ["服务端"],
    "实习": ["日常实习", "暑期实习"],
}

app = FastAPI(title="InterviewInsight API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    initialize_database(seed=True)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


def like_pattern(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def search_terms(keyword: str) -> list[list[str]]:
    raw_terms = [term.strip() for term in keyword.split() if term.strip()]
    if not raw_terms and keyword.strip():
        raw_terms = [keyword.strip()]

    terms: list[list[str]] = []
    for term in raw_terms[:8]:
        alternatives = [term]
        alternatives.extend(SEARCH_ALIASES.get(term.lower(), []))
        terms.append(list(dict.fromkeys(alternatives)))
    return terms


@app.get("/api/interviews")
def list_interviews(
    company_type: str = Query("全部"),
    position: str = Query("全部"),
    difficulty: str = Query("全部"),
    source_platform: str = Query("全部"),
    tag: str = Query("全部"),
    keyword: str = Query(""),
    sort: Literal["latest", "hot"] = "latest",
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=500),
) -> dict:
    where = []
    params: list[object] = []

    if company_type != "全部":
        where.append("company_type = ?")
        params.append(company_type)
    if position != "全部":
        where.append("(position_type = ? OR position LIKE ?)")
        params.extend([position, f"%{position}%"])
    if difficulty != "全部":
        where.append("difficulty = ?")
        params.append(difficulty)
    if source_platform != "全部":
        where.append("source_platform = ?")
        params.append(source_platform)
    if tag != "全部":
        where.append("skills LIKE ?")
        params.append(f"%{tag}%")
    for alternatives in search_terms(keyword):
        field_clauses = []
        for term in alternatives:
            for field in SEARCH_FIELDS:
                field_clauses.append(f"{field} LIKE ? ESCAPE '\\'")
                params.append(like_pattern(term))
        where.append(f"({' OR '.join(field_clauses)})")

    clause = f"WHERE {' AND '.join(where)}" if where else ""
    order_by = "ORDER BY publish_time DESC, created_at DESC"
    if sort == "hot":
        order_by = "ORDER BY (likes + collections) DESC, publish_time DESC"

    offset = (page - 1) * page_size
    with get_connection() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM interview_experience {clause}", params).fetchone()[0]
        rows = conn.execute(
            f"""
            SELECT * FROM interview_experience
            {clause}
            {order_by}
            LIMIT ? OFFSET ?
            """,
            [*params, page_size, offset],
        ).fetchall()

    return {
        "items": [row_to_dict(row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@app.get("/api/interviews/{interview_id}")
def get_interview(interview_id: str) -> dict:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM interview_experience WHERE id = ?", [interview_id]).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Interview experience not found")
    return row_to_dict(row)


@app.get("/api/tags")
def get_tags() -> dict:
    with get_connection() as conn:
        rows = conn.execute("SELECT skills FROM interview_experience").fetchall()
    counter: Counter[str] = Counter()
    for row in rows:
        for skill in json.loads(row["skills"] or "[]"):
            counter[skill] += 1
    return {"items": [{"name": name, "count": count} for name, count in counter.most_common()]}


@app.get("/api/sources")
def get_sources() -> dict:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT source_platform AS name, COUNT(*) AS count
            FROM interview_experience
            GROUP BY source_platform
            ORDER BY count DESC, name ASC
            """
        ).fetchall()
    return {"items": [{"name": row["name"], "count": row["count"]} for row in rows]}


@app.get("/api/statistics")
def get_statistics() -> dict:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM interview_experience").fetchall()

    items = [row_to_dict(row) for row in rows]
    company_type = Counter(item["company_type"] for item in items)
    position_type = Counter(item["position_type"] for item in items)
    difficulty = Counter(item["difficulty"] for item in items)
    skills: Counter[str] = Counter()
    questions: Counter[str] = Counter()

    for item in items:
        skills.update(item["skills"])
        questions.update(item["questions"])

    return {
        "total": len(items),
        "company_type": dict(company_type),
        "position_type": dict(position_type),
        "difficulty": dict(difficulty),
        "source_platform": dict(Counter(item["source_platform"] for item in items)),
        "top_skills": [{"name": name, "count": count} for name, count in skills.most_common(10)],
        "top_questions": [{"question": name, "count": count} for name, count in questions.most_common(8)],
    }


def normalize_difficulty(value: str | None) -> str:
    mapping = {
        "easy": "简单",
        "medium": "中等",
        "hard": "困难",
        "简单": "简单",
        "中等": "中等",
        "困难": "困难",
    }
    return mapping.get(str(value or "").lower(), "中等")


def guide_question(question: dict, source: str, category: str, module: str) -> dict:
    return {
        "id": str(question.get("id") or f"{category}-{module}-{abs(hash(question.get('question', '')))}"),
        "question": question.get("question", ""),
        "tags": question.get("tags", []),
        "difficulty": normalize_difficulty(question.get("difficulty")),
        "source": source,
        "category": category,
        "module": module,
        "frequency": int(question.get("frequency") or 1),
    }


@app.get("/api/question-bank")
def get_question_bank() -> dict:
    categories: list[dict] = []
    guide_question_count = 0
    if GUIDE_PATH.exists():
        guide = json.loads(GUIDE_PATH.read_text(encoding="utf-8"))
        source_name = guide.get("meta", {}).get("title", "AI Interview Guide")

        for level in guide.get("levels", []):
            modules = []
            for module in level.get("modules", []):
                questions = [
                    guide_question(question, source_name, level.get("name", ""), module.get("module_name", ""))
                    for question in module.get("questions", [])
                ]
                guide_question_count += len(questions)
                modules.append(
                    {
                        "id": module.get("module_id", ""),
                        "name": module.get("module_name", ""),
                        "description": f"{module.get('question_count', len(questions))} 题",
                        "questions": questions,
                    }
                )
            categories.append(
                {
                    "id": f"level-{level.get('level')}",
                    "name": f"Level {level.get('level')} · {level.get('name')}",
                    "description": f"适合 {level.get('experience', '不限经验')}",
                    "source": "题库文件",
                    "questions_count": sum(len(module["questions"]) for module in modules),
                    "modules": modules,
                }
            )

        bigtech_modules = []
        for company, questions in guide.get("bigtech_real_interviews", {}).items():
            normalized_questions = [
                guide_question(
                    {
                        "id": f"bigtech-{company}-{index + 1}",
                        "question": question,
                        "tags": [company, "大厂真题"],
                        "difficulty": "hard",
                    },
                    source_name,
                    "大厂真题",
                    company,
                )
                for index, question in enumerate(questions)
            ]
            guide_question_count += len(normalized_questions)
            bigtech_modules.append(
                {
                    "id": f"bigtech-{company}",
                    "name": company,
                    "description": "真实大厂追问题",
                    "questions": normalized_questions,
                }
            )
        if bigtech_modules:
            categories.append(
                {
                    "id": "bigtech-real",
                    "name": "大厂真题",
                    "description": "按公司归档的真实面试追问",
                    "source": "题库文件",
                    "questions_count": sum(len(module["questions"]) for module in bigtech_modules),
                    "modules": bigtech_modules,
                }
            )

    return {
        "meta": {
            "total_questions": guide_question_count,
            "guide_questions": guide_question_count,
            "category_count": len(categories),
        },
        "categories": categories,
    }
