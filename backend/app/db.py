from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
DB_PATH = DATA_DIR / "interviews.db"
SEED_PATH = DATA_DIR / "cleaned" / "interviews.json"


def get_connection() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def initialize_database(seed: bool = True) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS interview_experience (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                company_type TEXT NOT NULL,
                position TEXT NOT NULL,
                position_type TEXT NOT NULL,
                type TEXT NOT NULL,
                interview_rounds TEXT NOT NULL,
                source_platform TEXT NOT NULL,
                source_url TEXT,
                publish_time TEXT,
                likes INTEGER DEFAULT 0,
                collections INTEGER DEFAULT 0,
                difficulty TEXT NOT NULL,
                summary TEXT NOT NULL,
                raw_content TEXT NOT NULL,
                structured_questions TEXT NOT NULL,
                questions TEXT NOT NULL,
                skills TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_company_type ON interview_experience(company_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_position_type ON interview_experience(position_type)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_difficulty ON interview_experience(difficulty)")
        count = conn.execute("SELECT COUNT(*) FROM interview_experience").fetchone()[0]

    if seed and count == 0 and SEED_PATH.exists():
        records = json.loads(SEED_PATH.read_text(encoding="utf-8"))
        upsert_interviews(records)


def upsert_interviews(records: list[dict[str, Any]]) -> None:
    now = datetime.utcnow().isoformat(timespec="seconds")
    with get_connection() as conn:
        for item in records:
            conn.execute(
                """
                INSERT INTO interview_experience (
                    id, title, company, company_type, position, position_type, type,
                    interview_rounds, source_platform, source_url, publish_time, likes,
                    collections, difficulty, summary, raw_content, structured_questions,
                    questions, skills, created_at, updated_at
                )
                VALUES (
                    :id, :title, :company, :company_type, :position, :position_type, :type,
                    :interview_rounds, :source_platform, :source_url, :publish_time, :likes,
                    :collections, :difficulty, :summary, :raw_content, :structured_questions,
                    :questions, :skills, :created_at, :updated_at
                )
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    company=excluded.company,
                    company_type=excluded.company_type,
                    position=excluded.position,
                    position_type=excluded.position_type,
                    type=excluded.type,
                    interview_rounds=excluded.interview_rounds,
                    source_platform=excluded.source_platform,
                    source_url=excluded.source_url,
                    publish_time=excluded.publish_time,
                    likes=excluded.likes,
                    collections=excluded.collections,
                    difficulty=excluded.difficulty,
                    summary=excluded.summary,
                    raw_content=excluded.raw_content,
                    structured_questions=excluded.structured_questions,
                    questions=excluded.questions,
                    skills=excluded.skills,
                    updated_at=excluded.updated_at
                """,
                {
                    **item,
                    "structured_questions": json.dumps(item.get("structured_questions", []), ensure_ascii=False),
                    "questions": json.dumps(item.get("questions", []), ensure_ascii=False),
                    "skills": json.dumps(item.get("skills", []), ensure_ascii=False),
                    "likes": int(item.get("likes") or 0),
                    "collections": int(item.get("collections") or 0),
                    "source_url": item.get("source_url") or "",
                    "publish_time": item.get("publish_time") or "",
                    "created_at": item.get("created_at") or now,
                    "updated_at": now,
                },
            )
        conn.commit()


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["structured_questions"] = json.loads(item["structured_questions"] or "[]")
    item["questions"] = json.loads(item["questions"] or "[]")
    item["skills"] = json.loads(item["skills"] or "[]")
    return item
