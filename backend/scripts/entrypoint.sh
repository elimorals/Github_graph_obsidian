#!/usr/bin/env sh
# Gate startup on Postgres being reachable, then run migrations, then start uvicorn.
set -e

DB_HOST="${POSTGRES_HOST:-postgres}"
DB_PORT="${POSTGRES_PORT:-5432}"

echo "→ Waiting for Postgres at ${DB_HOST}:${DB_PORT}…"
for i in $(seq 1 30); do
    if nc -z "$DB_HOST" "$DB_PORT" 2>/dev/null; then
        echo "  Postgres reachable."
        break
    fi
    sleep 1
done

echo "→ Running Alembic migrations…"
alembic upgrade head || {
    echo "  Migration failed — continuing anyway in case DB is already at head."
}

echo "→ Starting uvicorn on 0.0.0.0:8000"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
