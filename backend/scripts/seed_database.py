from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))

from backend.app.db import SEED_PATH, initialize_database, upsert_interviews  # noqa: E402


def main() -> None:
    seed_path = Path(sys.argv[1]) if len(sys.argv) > 1 else SEED_PATH
    if not seed_path.is_absolute():
        seed_path = ROOT_DIR / seed_path
    if not seed_path.exists():
        raise SystemExit(f"Seed file not found: {seed_path}")
    initialize_database(seed=False)
    records = json.loads(seed_path.read_text(encoding="utf-8"))
    upsert_interviews(records)
    print(f"Seeded {len(records)} interview records from {seed_path}")


if __name__ == "__main__":
    main()
