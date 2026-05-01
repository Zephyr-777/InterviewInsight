from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from backend.app.db import initialize_database, upsert_interviews  # noqa: E402


BIG_COMPANIES = ("字节", "阿里", "腾讯", "百度", "美团", "快手", "京东", "网易", "华为", "小米")


def read_payload(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
        raise SystemExit("Input JSON must contain an entries array.")
    return payload


def clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_company(company: str) -> tuple[str, str]:
    company = clean_text(company) or "未知"
    if company.startswith("通用"):
        return company, "大厂"
    if any(name in company for name in BIG_COMPANIES):
        return company, "大厂"
    return company, "中厂"


def infer_position_type(entry: dict[str, Any]) -> str:
    title = clean_text(entry.get("标题"))
    position = clean_text(entry.get("岗位"))
    tags = " ".join(clean_text(tag) for tag in entry.get("关键词标签", []))
    position_text = f"{title} {position}"
    full_text = f"{position_text} {tags}"

    if re.search(r"AI应用|智能客服|产品经理|AIGC|AI产品", position_text, re.I):
        return "AI应用"
    if re.search(r"后端|服务端|Java|Go|Spring|数据库", position_text, re.I):
        return "后端"
    if re.search(r"大模型|LLM|RAG|Agent|Transformer|推理|微调|RLHF", position_text, re.I):
        return "大模型"
    if re.search(r"算法|机器学习|推荐|NLP|CV|数据科学|深度学习|ML", position_text, re.I):
        return "算法"
    if re.search(r"RAG|Agent|大模型|LLM|Transformer|推理|微调|RLHF", full_text, re.I):
        return "大模型"
    if re.search(r"算法|机器学习|推荐|NLP|CV|数据科学|深度学习|ML", full_text, re.I):
        return "算法"
    return "AI应用"


def normalize_difficulty(value: str) -> str:
    value = clean_text(value)
    if "高" in value:
        return "困难"
    if "低" in value or "简单" in value:
        return "简单"
    return "中等"


def infer_type(entry: dict[str, Any]) -> str:
    text = " ".join(
        [
            clean_text(entry.get("标题")),
            clean_text(entry.get("岗位")),
            clean_text(entry.get("原文摘要")),
            clean_text(entry.get("面试流程")),
        ]
    )
    return "实习" if "实习" in text else "校招"


def build_raw_content(entry: dict[str, Any]) -> str:
    questions = entry.get("面试题目", [])
    question_text = "\n".join(f"{idx + 1}. {clean_text(question)}" for idx, question in enumerate(questions))
    parts = [
        f"标题：{clean_text(entry.get('标题'))}",
        f"公司：{clean_text(entry.get('公司'))}",
        f"岗位：{clean_text(entry.get('岗位'))}",
        f"地区：{clean_text(entry.get('地区'))}",
        f"面试轮次：{clean_text(entry.get('面试轮次'))}",
        f"面试流程：{clean_text(entry.get('面试流程'))}",
        f"结果信息：{clean_text(entry.get('结果信息'))}",
        f"原文摘要：{clean_text(entry.get('原文摘要'))}",
        "面试题目：",
        question_text,
    ]
    return "\n".join(part for part in parts if part.strip())


def normalize_entry(entry: dict[str, Any], source_platform: str) -> dict[str, Any]:
    company, company_type = normalize_company(entry.get("公司", ""))
    questions = [clean_text(question) for question in entry.get("面试题目", []) if clean_text(question)]
    skills = [clean_text(tag) for tag in entry.get("关键词标签", []) if clean_text(tag)]
    rounds = clean_text(entry.get("面试轮次")) or "未知"
    flow = clean_text(entry.get("面试流程"))
    summary = clean_text(entry.get("原文摘要"))
    if not summary:
        summary = f"{company}{clean_text(entry.get('岗位'))}面试围绕{flow or '技术基础与项目经验'}展开，重点考察{('、'.join(skills[:5]) or '岗位核心能力')}。"

    return {
        "id": f"manual-structured-{entry.get('id')}",
        "title": clean_text(entry.get("标题")) or f"{company}面经",
        "company": company,
        "company_type": company_type,
        "position": clean_text(entry.get("岗位")) or "技术岗位",
        "position_type": infer_position_type(entry),
        "type": infer_type(entry),
        "interview_rounds": rounds,
        "source_platform": source_platform,
        "source_url": clean_text(entry.get("链接")),
        "publish_time": clean_text(entry.get("发布时间")),
        "likes": 0,
        "collections": 0,
        "difficulty": normalize_difficulty(entry.get("难度评价", "")),
        "summary": summary,
        "raw_content": build_raw_content(entry),
        "structured_questions": [{"round": rounds, "questions": questions}],
        "questions": questions,
        "skills": skills,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Import manually structured interview JSON into InterviewInsight.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT_DIR / "data" / "cleaned" / "manual_structured_interviews.json")
    parser.add_argument("--source-platform", default="手动导入")
    parser.add_argument("--load-db", action="store_true")
    args = parser.parse_args()

    payload = read_payload(args.input)
    records = [normalize_entry(entry, args.source_platform) for entry in payload["entries"]]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.load_db:
        initialize_database(seed=False)
        upsert_interviews(records)

    print(f"Imported {len(records)} structured records -> {args.output}")


if __name__ == "__main__":
    main()
