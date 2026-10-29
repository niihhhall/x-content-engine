"""Apply db/schema.sql to the database in DATABASE_URL (.env). Safe to re-run."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import psycopg  # noqa: E402

from engine.db import database_url  # noqa: E402


def main() -> None:
    sql = (ROOT / "db" / "schema.sql").read_text(encoding="utf-8")
    with psycopg.connect(database_url(), autocommit=True) as conn:
        conn.execute(sql)
        tables = conn.execute(
            "SELECT table_name, table_type FROM information_schema.tables "
            "WHERE table_schema = 'public' ORDER BY 1"
        ).fetchall()
        vector = conn.execute(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        ).fetchone()
    for name, kind in tables:
        print(f"{name:<18} {kind}")
    print("pgvector:", vector[0] if vector else "missing")


if __name__ == "__main__":
    main()
