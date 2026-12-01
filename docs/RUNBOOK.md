# Operations Runbook

## Local Startup
```bash
cp .env.example .env
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python /app/../scripts/seed-data.py
```

## Health Checks
- API Liveness: `GET /api/v1/health`
- API Readiness (DB + Redis + S3): `GET /api/v1/ready`
- Celery Worker Monitoring: Flower at `http://localhost:5555`

## Audit Integrity Verification
```bash
python scripts/verify-audit-chain.py
# Or via API (Auditor/Admin token):
curl -H "Authorization: Bearer $TOKEN" http://localhost:8000/api/v1/audit/verify-chain
```

## Rollback Procedure
1. Roll back application container tag to previous known-good release.
2. If a database migration caused regression: `alembic downgrade -1`.
3. Verify `/api/v1/ready` returns `"status": "ready"`.
