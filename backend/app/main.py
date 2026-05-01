from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import re
from typing import Literal
from urllib import error, request

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .db import ROOT_DIR, get_connection, initialize_database, row_to_dict


FRONTEND_DIR = ROOT_DIR / "frontend"
GUIDE_PATH = ROOT_DIR / "data" / "cleaned" / "ai_interview_guide_full.json"
ENV_PATH = ROOT_DIR / ".env"
DEFAULT_MIMO_API_BASE = "https://api.canopywave.io/v1"
DEFAULT_MIMO_MODEL = "xiaomimimo/mimo-v2.5"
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
QUESTION_TOPICS = [
    ("llm-basics", "LLM 基础与模型原理", ("llm", "大模型", "transformer", "attention", "token", "位置编码", "self-attention", "多头注意力")),
    ("rag-system", "RAG 系统设计", ("rag", "检索增强", "知识库", "向量数据库", "向量检索", "召回", "切分", "embedding", "rerank", "重排")),
    ("agent", "Agent 与工具调用", ("agent", "智能体", "tool", "function calling", "mcp", "react", "workflow", "工具调用", "多agent")),
    ("llm-eval", "大模型评估", ("评估", "效果", "准确率", "质量", "指标", "badcase", "召回率", "相关性")),
    ("prompt", "Prompt 工程", ("prompt", "提示词", "cot", "few-shot", "temperature", "top-p", "结构化输出")),
    ("llm-inference", "模型推理优化", ("推理", "部署", "量化", "kv cache", "vllm", "sglang", "吞吐", "延迟", "batch")),
    ("model-training", "模型训练与微调", ("训练", "微调", "sft", "lora", "rlhf", "dpo", "灾难性遗忘")),
    ("backend", "后端工程", ("后端", "接口", "http", "api", "服务", "限流", "缓存", "并发", "协程", "线程", "jvm", "hashmap", "reentrantlock", "synchronized", "threadlocal")),
    ("database", "数据库与索引", ("mysql", "数据库", "索引", "sql", "事务", "redis")),
    ("algorithm", "算法与数据结构", ("算法", "复杂度", "动态规划", "链表", "排序", "二叉树")),
    ("project-review", "项目复盘与方案取舍", ("项目", "方案", "取舍", "复盘", "失败", "难点", "亮点")),
    ("system-design", "系统设计", ("系统设计", "架构", "高并发", "稳定性", "监控", "排查", "权限")),
    ("product", "产品分析与用户体验", ("产品", "用户体验", "转化", "留存")),
    ("hr-fit", "HR 与职业匹配", ("hr", "实习时间", "职业", "团队", "匹配", "薪资", "到岗")),
]


class ChatTurn(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class LlmChatRequest(BaseModel):
    message: str
    question: str | None = None
    interview_id: str | None = None
    history: list[ChatTurn] = []


def load_local_env() -> None:
    if not ENV_PATH.exists():
        return
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_local_env()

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


def normalize_question_text(question: str) -> str:
    normalized = question.lower().strip()
    normalized = re.sub(r"[？?。！!，,、：:；;（）()\[\]【】\"'“”‘’\s]+", "", normalized)
    return normalized


def question_topic(question: str, skills: list[str]) -> tuple[str, str]:
    question_text = question.lower()
    for key, label, keywords in QUESTION_TOPICS:
        if any(keyword.lower() in question_text for keyword in keywords):
            return key, label

    compact = normalize_question_text(question)
    return f"question-{compact[:36]}", "综合问题"


def short_question(question: str, limit: int = 42) -> str:
    text = question.strip()
    return text if len(text) <= limit else f"{text[:limit]}..."


def is_interview_question(question: str) -> bool:
    text = question.strip()
    if len(text) < 6 or len(text) > 120:
        return False
    question_signals = (
        "?",
        "？",
        "什么",
        "如何",
        "怎么",
        "为什么",
        "区别",
        "介绍",
        "解释",
        "设计",
        "实现",
        "优化",
        "排查",
        "说一下",
        "讲一下",
        "聊聊",
        "是否",
        "哪些",
        "怎样",
    )
    return any(signal in text for signal in question_signals)


def build_frequent_question_groups(items: list[dict], limit: int = 40) -> list[dict]:
    groups: dict[str, dict] = {}

    for item in items:
        heat = int(item.get("likes") or 0) + int(item.get("collections") or 0)
        for question in item["questions"]:
            if not is_interview_question(question):
                continue
            topic_key, topic_label = question_topic(question, item["skills"])
            normalized = normalize_question_text(question)
            key = topic_key if topic_label != "综合问题" else f"exact-{normalized}"
            group = groups.setdefault(
                key,
                {
                    "id": key,
                    "topic": topic_label,
                    "representative": question,
                    "variants": Counter(),
                    "tags": Counter(),
                    "companies": Counter(),
                    "positions": Counter(),
                    "difficulties": Counter(),
                    "sources": Counter(),
                    "occurrences": 0,
                    "heat": 0,
                    "examples": [],
                },
            )

            group["occurrences"] += 1
            group["heat"] += heat
            group["variants"][question] += 1
            group["companies"][item["company"]] += 1
            group["positions"][item["position_type"]] += 1
            group["difficulties"][item["difficulty"]] += 1
            group["sources"][item["source_platform"]] += 1
            group["tags"].update(item["skills"])
            if len(group["examples"]) < 5:
                group["examples"].append(
                    {
                        "interview_id": item["id"],
                        "company": item["company"],
                        "position": item["position"],
                        "question": question,
                        "difficulty": item["difficulty"],
                    }
                )

    results = []
    for group in groups.values():
        variant_question, variant_count = group["variants"].most_common(1)[0]
        company_count = len(group["companies"])
        position_count = len(group["positions"])
        score = group["occurrences"] * 6 + company_count * 3 + position_count * 2 + min(group["heat"] / 80, 12)
        results.append(
            {
                "id": group["id"],
                "topic": group["topic"],
                "question": variant_question,
                "short_question": short_question(variant_question),
                "count": group["occurrences"],
                "variant_count": len(group["variants"]),
                "company_count": company_count,
                "position_count": position_count,
                "heat": group["heat"],
                "score": round(score, 2),
                "top_tags": [{"name": name, "count": count} for name, count in group["tags"].most_common(6)],
                "companies": [{"name": name, "count": count} for name, count in group["companies"].most_common(6)],
                "positions": [{"name": name, "count": count} for name, count in group["positions"].most_common(4)],
                "difficulties": dict(group["difficulties"]),
                "sources": [{"name": name, "count": count} for name, count in group["sources"].most_common(4)],
                "variants": [{"question": name, "count": count} for name, count in group["variants"].most_common(8)],
                "examples": group["examples"],
            }
        )

    results.sort(key=lambda item: (item["score"], item["count"], item["company_count"]), reverse=True)
    return results[:limit]


def mimo_config() -> dict:
    api_key = os.getenv("MIMO_API_KEY", "")
    api_base = os.getenv("MIMO_API_BASE", DEFAULT_MIMO_API_BASE).rstrip("/")
    model = os.getenv("MIMO_MODEL", DEFAULT_MIMO_MODEL)
    style = os.getenv("MIMO_API_STYLE", "openai").lower()
    return {
        "api_key": api_key,
        "api_base": api_base,
        "model": model,
        "style": style,
        "configured": bool(api_key),
    }


def call_mimo(messages: list[dict], temperature: float = 0.35, max_tokens: int = 1400) -> str:
    config = mimo_config()
    if not config["configured"]:
        raise HTTPException(status_code=503, detail="MIMO_API_KEY is not configured")

    endpoint = f"{config['api_base']}/chat/completions"
    if config["style"] == "anthropic":
        system_messages = [message["content"] for message in messages if message["role"] == "system"]
        chat_messages = [message for message in messages if message["role"] in {"user", "assistant"}]
        endpoint = f"{config['api_base']}/v1/messages"
        payload = {
            "model": config["model"],
            "system": "\n\n".join(system_messages),
            "messages": chat_messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
    else:
        payload = {
            "model": config["model"],
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
    req = request.Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {config['api_key']}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:500]
        raise HTTPException(status_code=502, detail=f"MiMo request failed: {detail}") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MiMo request failed: {exc}") from exc

    if config["style"] == "anthropic":
        try:
            return "\n".join(block.get("text", "") for block in data["content"] if block.get("type") == "text").strip()
        except (KeyError, TypeError) as exc:
            raise HTTPException(status_code=502, detail="MiMo response format is not compatible") from exc
    else:
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise HTTPException(status_code=502, detail="MiMo response format is not compatible") from exc


def interview_search_context(query: str, interview_id: str | None = None, limit: int = 6) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM interview_experience").fetchall()
    items = [row_to_dict(row) for row in rows]

    if interview_id:
        selected = [item for item in items if item["id"] == interview_id]
        if selected:
            return selected[:1]

    terms = [term for terms in search_terms(query) for term in terms]
    terms.extend(re.findall(r"[A-Za-z0-9_+#.-]{2,}|[\u4e00-\u9fff]{2,}", query))
    terms = [term.lower() for term in dict.fromkeys(terms) if len(term.strip()) >= 2]

    scored = []
    for item in items:
        haystack = " ".join(
            [
                item["company"],
                item["position"],
                item["position_type"],
                item["summary"],
                item["raw_content"],
                " ".join(item["skills"]),
                " ".join(item["questions"]),
            ]
        ).lower()
        score = sum(1 for term in terms if term in haystack)
        if query and query.lower() in haystack:
            score += 4
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:limit]]


def format_context(items: list[dict], frequent_questions: list[dict] | None = None) -> str:
    blocks = []
    for item in items:
        blocks.append(
            "\n".join(
                [
                    f"公司：{item['company']}；岗位：{item['position']}；难度：{item['difficulty']}",
                    f"技术标签：{', '.join(item['skills'][:8])}",
                    f"总结：{item['summary']}",
                    "相关问题：" + "；".join(item["questions"][:8]),
                ]
            )
        )
    if frequent_questions:
        topic_lines = [
            f"{index + 1}. {item['topic']}：{item['question']}（出现 {item['count']} 次，覆盖 {item['company_count']} 家公司）"
            for index, item in enumerate(frequent_questions[:12])
        ]
        blocks.append("高频考点：\n" + "\n".join(topic_lines))
    return "\n\n---\n\n".join(blocks) if blocks else "暂无匹配数据库上下文。"


def item_matches_keyword(item: dict, keyword: str) -> bool:
    if not keyword.strip():
        return True
    terms = [term for terms in search_terms(keyword) for term in terms]
    terms.extend(re.findall(r"[A-Za-z0-9_+#.-]{2,}|[\u4e00-\u9fff]{2,}", keyword))
    terms = [term.lower() for term in dict.fromkeys(terms) if len(term.strip()) >= 2]
    haystack = " ".join(
        [
            item["company"],
            item["position"],
            item["position_type"],
            item["summary"],
            item["raw_content"],
            " ".join(item["skills"]),
            " ".join(item["questions"]),
        ]
    ).lower()
    return any(term in haystack for term in terms)


def frequent_group_matches_keyword(group: dict, keyword: str) -> bool:
    if not keyword.strip():
        return True
    terms = [term for terms in search_terms(keyword) for term in terms]
    terms.extend(re.findall(r"[A-Za-z0-9_+#.-]{2,}|[\u4e00-\u9fff]{2,}", keyword))
    terms = [term.lower() for term in dict.fromkeys(terms) if len(term.strip()) >= 2]
    haystack = " ".join(
        [
            group["topic"],
            group["question"],
            " ".join(tag["name"] for tag in group["top_tags"]),
            " ".join(variant["question"] for variant in group["variants"]),
            " ".join(company["name"] for company in group["companies"]),
        ]
    ).lower()
    return any(term in haystack for term in terms)


def local_frequent_points_answer(frequent_questions: list[dict], keyword: str = "") -> str:
    title = f"围绕「{keyword}」的数据库高频考点" if keyword else "全库高频考点"
    lines = [
        f"## {title}",
        "MiMo 暂时不可用，以下是基于数据库聚合规则生成的考点卡片：",
        "",
    ]
    for index, item in enumerate(frequent_questions[:10], start=1):
        tags = "、".join(tag["name"] for tag in item["top_tags"][:4]) or "综合能力"
        variants = "；".join(variant["question"] for variant in item["variants"][:3])
        companies = "、".join(company["name"] for company in item["companies"][:4]) or "多个来源"
        lines.extend(
            [
                f"### {index}. {item['topic']}",
                f"- 考点：{item['question']}",
                f"- 高频原因：出现 {item['count']} 次，覆盖 {item['company_count']} 家公司、{item['position_count']} 类岗位，相关标签包括 {tags}。",
                f"- 常见追问：{variants}",
                f"- 准备建议：围绕 {tags} 准备一个项目案例，补充方案取舍、指标评估、线上问题排查和可量化结果。",
                f"- 相关公司：{companies}",
                "",
            ]
        )
    lines.extend(
        [
            "## 复习优先级",
            "- Day 1-2：先复盘前 3 个最高频主题，整理标准回答和项目例子。",
            "- Day 3-4：补齐中间频率主题的原理、工程实现、评估指标。",
            "- Day 5：按常见追问做模拟问答，重点练习追问时的取舍解释。",
            "- Day 6：把每个考点关联到自己的项目经历。",
            "- Day 7：只刷错题和表达卡片，控制回答在 2-3 分钟内。",
        ]
    )
    return "\n".join(lines)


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

    for item in items:
        skills.update(item["skills"])

    frequent_questions = build_frequent_question_groups(items, limit=12)
    return {
        "total": len(items),
        "company_type": dict(company_type),
        "position_type": dict(position_type),
        "difficulty": dict(difficulty),
        "source_platform": dict(Counter(item["source_platform"] for item in items)),
        "top_skills": [{"name": name, "count": count} for name, count in skills.most_common(10)],
        "top_questions": frequent_questions,
    }


@app.get("/api/frequent-questions")
def get_frequent_questions(limit: int = Query(80, ge=10, le=120)) -> dict:
    if not isinstance(limit, int):
        limit = 80
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM interview_experience").fetchall()

    items = [row_to_dict(row) for row in rows]
    groups = build_frequent_question_groups(items, limit=limit)
    topic_counter = Counter(group["topic"] for group in groups)
    return {
        "items": groups,
        "total": len(groups),
        "source_question_count": sum(len(item["questions"]) for item in items),
        "topics": [{"name": name, "count": count} for name, count in topic_counter.most_common()],
        "logic": "按关键词和技术标签归入主题簇，合并表达相近的问题，再按出现次数、覆盖公司数、岗位覆盖和面经热度加权排序。",
    }


@app.get("/api/llm/config")
def get_llm_config() -> dict:
    config = mimo_config()
    return {
        "configured": config["configured"],
        "model": config["model"],
        "api_base": config["api_base"],
        "style": config["style"],
    }


@app.get("/api/llm/frequent-points")
def get_llm_frequent_points(keyword: str = Query("")) -> dict:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM interview_experience").fetchall()
    items = [row_to_dict(row) for row in rows]
    scoped_items = [item for item in items if item_matches_keyword(item, keyword)]
    if not scoped_items:
        scoped_items = items
    frequent_questions = build_frequent_question_groups(scoped_items, limit=30)
    scoped_frequent_questions = [group for group in frequent_questions if frequent_group_matches_keyword(group, keyword)]
    if keyword and scoped_frequent_questions:
        frequent_questions = scoped_frequent_questions
    context = format_context(scoped_items[:10], frequent_questions)
    target = f"围绕用户输入的关键词「{keyword}」" if keyword.strip() else "围绕全库"
    messages = [
        {
            "role": "system",
            "content": (
                "你是资深 AI/互联网实习面试教练。请只基于给定数据库上下文总结高频考点，不要编造数据。"
                "输出要像复习卡片，适合前端阅读。禁止寒暄，禁止横线分隔符。"
                "只使用 Markdown 二级/三级标题和短项目符号。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"请{target}提取高频考点。\n"
                "必须严格使用以下结构：\n"
                "## 高频考点总览：用 2 句话总结范围和结论。\n"
                "## 考点卡片：输出 4-8 张卡片，每张用三级标题，包含：考点、数据库证据、常见追问、面试答法、准备建议。\n"
                "## 复习路线：给 3-5 条优先级建议。\n"
                "每张卡片不超过 130 字，总回答尽量控制在 900 字以内。\n\n"
                f"{context}"
            ),
        },
    ]
    try:
        answer = call_mimo(messages, temperature=0.25, max_tokens=2200)
        fallback = False
        model_error = ""
    except HTTPException as exc:
        answer = local_frequent_points_answer(frequent_questions, keyword)
        fallback = True
        model_error = str(exc.detail)
    return {
        "model": mimo_config()["model"],
        "answer": answer,
        "input_groups": frequent_questions[:12],
        "keyword": keyword,
        "matched_interviews": len(scoped_items),
        "fallback": fallback,
        "model_error": model_error,
    }


@app.post("/api/llm/chat")
def llm_chat(payload: LlmChatRequest) -> dict:
    query = payload.question or payload.message
    context_items = interview_search_context(query, payload.interview_id, limit=6)
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM interview_experience").fetchall()
    frequent_questions = build_frequent_question_groups([row_to_dict(row) for row in rows], limit=20)
    context = format_context(context_items, frequent_questions)
    history = [{"role": turn.role, "content": turn.content} for turn in payload.history[-8:]]
    messages = [
        {
            "role": "system",
            "content": (
                "你是 InterviewInsight 的 MiMo 面试辅导助手，目标是帮用户产出能直接在中文实习面试中复述的答案。"
                "必须优先基于数据库上下文回答；上下文不足时，只能补充通用面试准备建议并明确说明。"
                "输出必须简洁、结构化、可背诵，禁止开场寒暄，禁止使用横线分隔符，禁止输出大段铺陈。"
                "请使用 Markdown，但只允许使用二级标题、短段落和项目符号。"
                "面试题回答固定使用以下结构："
                "## 30秒答案；## 链路拆解；## 面试追问；## 项目落点；## 避坑提醒。"
                "其中“30秒答案”控制在 120 字以内；“链路拆解”最多 5 个 bullet，每个 bullet 用“模块：做法”格式；"
                "“面试追问”给 3 个追问和一句答法；“项目落点”给 2 条可套用表达；总字数控制在 700 字以内。"
            ),
        },
        {
            "role": "user",
            "content": f"数据库上下文：\n{context}",
        },
        *history,
        {
            "role": "user",
            "content": payload.message,
        },
    ]
    answer = call_mimo(messages, temperature=0.35, max_tokens=1800)
    return {
        "model": mimo_config()["model"],
        "answer": answer,
        "contexts": [
            {
                "id": item["id"],
                "company": item["company"],
                "position": item["position"],
                "difficulty": item["difficulty"],
                "skills": item["skills"][:6],
            }
            for item in context_items
        ],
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
