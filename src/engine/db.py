"""Neon Postgres connection helper (psycopg 3 + pgvector)."""
from __future__ import annotations

import os

import psycopg
from pgvector.psycopg import register_vector

from ._env import load_env


def database_url() -> str:
    load_env()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set in the environment or .env")
    return url


def connect(autocommit: bool = False) -> psycopg.Connection:
    """Open a connection with the pgvector type registered."""
    conn = psycopg.connect(database_url(), autocommit=autocommit)
    register_vector(conn)
    return conn
