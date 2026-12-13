#!/bin/sh
set -eu

export FRONTEND_BASE_URL="${FRONTEND_BASE_URL:-${RENDER_EXTERNAL_URL:-}}"
: "${FRONTEND_BASE_URL:?Set FRONTEND_BASE_URL to the HTTPS address of nexud}"
export CORS_ORIGINS="${CORS_ORIGINS:-${FRONTEND_BASE_URL}}"

case "${RUN_DB_MIGRATIONS:-true}" in
    true) alembic upgrade head ;;
    false) ;;
    *) echo "RUN_DB_MIGRATIONS must be true or false" >&2; exit 1 ;;
esac
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log --no-proxy-headers
