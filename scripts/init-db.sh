#!/usr/bin/env bash
# ============================================================
# ScholarFlow — Database Initialization Script
# Runs Alembic migrations and seeds initial data.
# Usage: ./scripts/init-db.sh
# ============================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
BACKEND_DIR="${PROJECT_ROOT}/backend"

# Colours for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Colour

log_info()  { echo -e "${BLUE}[INFO]${NC}  $*"; }
log_ok()    { echo -e "${GREEN}[OK]${NC}    $*"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
log_error() { echo -e "${RED}[ERROR]${NC} $*"; }

# -----------------------------------------------------------
# Pre-flight checks
# -----------------------------------------------------------
if [ ! -d "${BACKEND_DIR}" ]; then
    log_error "Backend directory not found at ${BACKEND_DIR}"
    exit 1
fi

cd "${BACKEND_DIR}"

# Check required env vars
if [ -z "${DATABASE_URL_SYNC:-}" ] && [ -z "${DATABASE_URL:-}" ]; then
    if [ -f "${PROJECT_ROOT}/.env" ]; then
        log_info "Loading environment from ${PROJECT_ROOT}/.env"
        set -a
        # shellcheck disable=SC1091
        source "${PROJECT_ROOT}/.env"
        set +a
    else
        log_error "No DATABASE_URL or .env file found. Set DATABASE_URL_SYNC or create .env"
        exit 1
    fi
fi

# -----------------------------------------------------------
# Wait for PostgreSQL
# -----------------------------------------------------------
log_info "Waiting for PostgreSQL to be ready..."

MAX_RETRIES=30
RETRY_COUNT=0
until python -c "
import sqlalchemy, os, sys
url = os.environ.get('DATABASE_URL_SYNC', os.environ.get('DATABASE_URL', '')).replace('+asyncpg', '')
engine = sqlalchemy.create_engine(url)
try:
    with engine.connect() as conn:
        conn.execute(sqlalchemy.text('SELECT 1'))
    sys.exit(0)
except Exception:
    sys.exit(1)
" 2>/dev/null; do
    RETRY_COUNT=$((RETRY_COUNT + 1))
    if [ ${RETRY_COUNT} -ge ${MAX_RETRIES} ]; then
        log_error "PostgreSQL not reachable after ${MAX_RETRIES} attempts. Aborting."
        exit 1
    fi
    log_warn "PostgreSQL not ready yet (attempt ${RETRY_COUNT}/${MAX_RETRIES}). Retrying in 2s..."
    sleep 2
done

log_ok "PostgreSQL is ready."

# -----------------------------------------------------------
# Run Alembic Migrations
# -----------------------------------------------------------
log_info "Running Alembic migrations..."

if [ -d "alembic" ] && [ -f "alembic.ini" ]; then
    alembic upgrade head
    log_ok "Alembic migrations applied successfully."
elif [ -d "alembic" ]; then
    log_warn "alembic/ directory exists but no alembic.ini found. Attempting migration anyway..."
    alembic upgrade head || log_warn "Migration had issues — check output above."
else
    log_warn "No alembic directory found. Skipping migrations."
fi

# -----------------------------------------------------------
# Seed Data
# -----------------------------------------------------------
log_info "Seeding initial data..."

SEED_SCRIPT="${SCRIPT_DIR}/seed-data.py"
if [ -f "${SEED_SCRIPT}" ]; then
    python "${SEED_SCRIPT}"
    log_ok "Seed data loaded successfully."
else
    log_warn "Seed script not found at ${SEED_SCRIPT}. Skipping seeding."
fi

# -----------------------------------------------------------
# Done
# -----------------------------------------------------------
echo ""
log_ok "============================================"
log_ok "  ScholarFlow database initialised!"
log_ok "============================================"
echo ""
log_info "Services:"
log_info "  Backend API:  http://localhost:8000"
log_info "  Frontend:     http://localhost:3000"
log_info "  MinIO Console: http://localhost:9001"
log_info "  Flower:       http://localhost:5555"
echo ""
log_info "Default credentials:"
log_info "  Admin:    admin@scholarflow.in    / Admin@123456"
log_info "  Reviewer: reviewer@scholarflow.in / Reviewer@123"
log_info "  Auditor:  auditor@scholarflow.in  / Auditor@123"
