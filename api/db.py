"""Database connection for the API. DATABASE_URL is set by docker compose; the default suits local dev."""
import os

import psycopg

DSN = os.environ.get("DATABASE_URL", "postgresql://newspaper:newspaper@localhost:5432/newspaper")


def connect() -> psycopg.Connection:
    return psycopg.connect(DSN)
