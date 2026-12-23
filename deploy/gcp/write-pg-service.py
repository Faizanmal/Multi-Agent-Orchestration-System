#!/usr/bin/env python3
"""Write a mode-0600 libpq service file from DATABASE_URL without argv exposure."""
import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlparse

if len(sys.argv) != 2:
    raise SystemExit("usage: write-pg-service.py PATH")
parsed = urlparse(os.environ["DATABASE_URL"])
if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname or not parsed.path:
    raise SystemExit("DATABASE_URL must be a PostgreSQL URI")

values = {
    "host": parsed.hostname,
    "port": str(parsed.port or 5432),
    "dbname": unquote(parsed.path.lstrip("/")),
    "user": unquote(parsed.username or ""),
    "password": unquote(parsed.password or ""),
}
for key, value in parse_qsl(parsed.query, keep_blank_values=True):
    if key.replace("_", "").isalnum() and key not in {"service", "servicefile", "passfile"}:
        values[key] = value

def quote(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "") + "'"

path = Path(sys.argv[1])
path.write_text("[phase24]\n" + "".join(f"{key}={quote(value)}\n" for key, value in values.items()), encoding="utf-8")
path.chmod(0o600)
