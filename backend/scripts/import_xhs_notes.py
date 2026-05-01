from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from backend.app.db import initialize_database, upsert_interviews  # noqa: E402


KEYWORDS = ["大模型", "AI面试", "后端", "算法工程师", "实习", "面经", "大厂", "腾讯", "阿里", "字节", "百度"]
AD_PATTERNS = ["课程", "训练营", "简历修改", "内推付费", "资料包", "私信领取", "带你上岸", "一对一辅导"]
COMPANY_MAP = {
    "字节": ("字节跳动", "大厂"),
    "腾讯": ("腾讯", "大厂"),
    "阿里": ("阿里", "大厂"),
    "百度": ("百度", "大厂"),
    "美团": ("美团", "大厂"),
    "快手": ("快手", "大厂"),
    "小红书": ("小红书", "大厂"),
    "网易": ("网易", "大厂"),
    "商汤": ("商汤科技", "中厂"),
    "旷视": ("旷视科技", "中厂"),
    "MiniMax": ("MiniMax", "中厂"),
    "智谱": ("智谱AI", "中厂"),
    "月之暗面": ("月之暗面", "中厂"),
}
SKILL_PATTERNS = {
    "RAG": r"\bRAG\b|检索增强|向量检索",
    "Transformer": r"Transformer|Attention|注意力机制",
    "Agent": r"\bAgent\b|智能体",
    "LLM推理优化": r"推理优化|KV Cache|量化|并发|吞吐",
    "Prompt Engineering": r"Prompt|提示词",
    "向量数据库": r"向量数据库|Milvus|Faiss|pgvector",
    "Python": r"Python",
    "Java": r"\bJava\b|JVM|Spring",
    "Go": r"\bGo\b|Golang",
    "MySQL": r"MySQL|索引|事务|隔离级别",
    "Redis": r"Redis|缓存|分布式锁",
    "操作系统": r"进程|线程|协程|死锁|内存管理",
    "计算机网络": r"TCP|HTTP|HTTPS|网络",
    "算法": r"算法|LeetCode|动态规划|二叉树|排序",
    "机器学习": r"机器学习|深度学习|模型训练|特征",
}


def read_records(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as fp:
            return list(csv.DictReader(fp))
    return json.loads(path.read_text(encoding="utf-8"))


def text_of(note: dict[str, Any]) -> str:
    return f"{note.get('title', '')}\n{note.get('content') or note.get('正文内容') or note.get('desc') or ''}".strip()


def is_real_interview(note: dict[str, Any]) -> bool:
    text = text_of(note)
    if len(text) < 100:
        return False
    if any(pattern in text for pattern in AD_PATTERNS):
        return False
    has_process = bool(re.search(r"一面|二面|三面|hr面|HR面|[1-5]\s*轮|流程|面试官", text, re.I))
    has_question = bool(re.search(r"问了|问题|考察|手撕|代码|项目|八股|算法", text))
    has_position = bool(re.search(r"大模型|AI|后端|算法|工程师|开发|实习|校招", text, re.I))
    return has_process and has_question and has_position


def extract_company(text: str) -> tuple[str, str]:
    for alias, value in COMPANY_MAP.items():
        if alias.lower() in text.lower():
            return value
    return ("未知", "中厂")


def extract_position(text: str) -> tuple[str, str]:
    if re.search(r"大模型|LLM|RAG|Agent", text, re.I):
        return ("大模型应用开发", "大模型")
    if re.search(r"AI应用|AIGC|人工智能", text, re.I):
        return ("AI应用工程师", "AI应用")
    if re.search(r"后端|服务端|Java|Go|Spring", text, re.I):
        return ("后端开发", "后端")
    if re.search(r"算法|机器学习|推荐|NLP|CV", text, re.I):
        return ("算法工程师", "算法")
    return ("技术实习生", "其他")


def extract_rounds(text: str) -> str:
    round_names = set(re.findall(r"[一二三四五]面|HR面|hr面", text))
    numeric = re.search(r"([1-5])\s*轮", text)
    if numeric:
        return f"{numeric.group(1)}轮"
    if round_names:
        return f"{len(round_names)}轮"
    return "未知"


def extract_questions(text: str) -> list[str]:
    questions: list[str] = []
    for line in re.split(r"[\n。；;]", text):
        line = re.sub(r"^\s*[\d一二三四五、.）) -]+", "", line).strip()
        if 8 <= len(line) <= 80 and re.search(r"问|为什么|怎么|如何|区别|实现|手撕|设计|原理|项目", line):
            questions.append(line)
    seen: set[str] = set()
    unique = []
    for question in questions:
        if question not in seen:
            unique.append(question)
            seen.add(question)
    return unique[:12]


def extract_structured_questions(text: str, questions: list[str]) -> list[dict[str, Any]]:
    chunks = re.split(r"(?=(?:一面|二面|三面|四面|HR面|hr面))", text)
    result = []
    for chunk in chunks:
        title_match = re.match(r"(一面|二面|三面|四面|HR面|hr面)", chunk.strip())
        if not title_match:
            continue
        round_questions = extract_questions(chunk)
        if round_questions:
            result.append({"round": title_match.group(1).upper().replace("HR", "HR"), "questions": round_questions})
    if result:
        return result
    return [{"round": "综合面试", "questions": questions}]


def extract_skills(text: str) -> list[str]:
    return [name for name, pattern in SKILL_PATTERNS.items() if re.search(pattern, text, re.I)]


def infer_difficulty(text: str, questions: list[str], skills: list[str]) -> str:
    score = 0
    if len(questions) >= 8:
        score += 1
    if len(skills) >= 6:
        score += 1
    if re.search(r"手撕|系统设计|推理优化|底层|源码|困难|压力", text):
        score += 1
    if score >= 3:
        return "困难"
    if score >= 1:
        return "中等"
    return "简单"


def summarize(company: str, position: str, rounds: str, skills: list[str]) -> str:
    skill_text = "、".join(skills[:5]) if skills else "项目理解和基础能力"
    return f"{company}{position}面试共{rounds}，重点围绕{skill_text}展开，既考察技术基础，也关注项目落地细节与表达完整度。"


def normalize(note: dict[str, Any], source_platform: str = "小红书") -> dict[str, Any] | None:
    if not is_real_interview(note):
        return None
    text = re.sub(r"\s+", "\n", text_of(note)).strip()
    company, company_type = extract_company(text)
    position, position_type = extract_position(text)
    rounds = extract_rounds(text)
    questions = extract_questions(text)
    skills = extract_skills(text)
    item_id = hashlib.sha1(f"{note.get('source_url', '')}{note.get('title', '')}{text[:120]}".encode("utf-8")).hexdigest()[:16]
    return {
        "id": item_id,
        "title": (note.get("title") or "未命名面经").strip(),
        "company": company,
        "company_type": company_type,
        "position": position,
        "position_type": position_type,
        "type": "实习" if "实习" in text else "校招",
        "interview_rounds": rounds,
        "source_platform": note.get("source_platform") or source_platform,
        "source_url": note.get("source_url") or note.get("url") or "",
        "publish_time": note.get("publish_time") or note.get("发布时间") or "",
        "likes": note.get("likes") or note.get("点赞") or 0,
        "collections": note.get("collections") or note.get("收藏") or 0,
        "difficulty": infer_difficulty(text, questions, skills),
        "summary": summarize(company, position, rounds, skills),
        "raw_content": text,
        "structured_questions": extract_structured_questions(text, questions),
        "questions": questions,
        "skills": skills,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Import exported Xiaohongshu notes into InterviewInsight.")
    parser.add_argument("input", type=Path, help="JSON or CSV file exported from a compliant data source")
    parser.add_argument("--output", type=Path, default=ROOT_DIR / "data" / "cleaned" / "interviews.imported.json")
    parser.add_argument("--load-db", action="store_true", help="Insert cleaned records into SQLite")
    parser.add_argument("--source-platform", default="小红书", help="Source platform label, e.g. 小红书/公众号/知乎/博客")
    args = parser.parse_args()

    raw = read_records(args.input)
    cleaned = [item for item in (normalize(note, args.source_platform) for note in raw) if item]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.load_db:
        initialize_database(seed=False)
        upsert_interviews(cleaned)

    print(f"Read {len(raw)} notes, kept {len(cleaned)} real interview records -> {args.output}")


if __name__ == "__main__":
    main()
