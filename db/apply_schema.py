"""Apply db/schema.sql to the database in DATABASE_URL (.env). Safe to re-run."""
import os
import re
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent


def database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    match = re.search(r"^DATABASE_URL=(.+)$", (ROOT / ".env").read_text(), re.M)
    if not match:
        raise SystemExit("DATABASE_URL not set in environment or .env")
    return match.group(1).strip()


def main() -> None:
    sql = (ROOT / "db" / "schema.sql").read_text()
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
