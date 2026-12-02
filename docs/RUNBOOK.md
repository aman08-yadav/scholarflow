# Operations Runbook (₹0 Free-Tier Production Stack)

## Stack Overview
- **Frontend:** Vercel Hobby (`https://frontend-ruddy-beta-31.vercel.app`)
- **Backend API + PG OCR Worker (Production):** Render Free (`https://scholarflow-api-uind.onrender.com`)
- **Backend API + PG OCR Worker (Staging):** Render Free (`https://scholarflow-api-staging.onrender.com`)
- **Database:** Neon Free (`production` & `staging` branches)
- **Object Storage:** Supabase Storage Free Private S3 (`scholarflow-documents`)
- **Email:** Brevo Free (`300 emails/day`)
- **Bot Protection:** Cloudflare Turnstile Free
- **Error Tracking:** Sentry Developer Free (PII-scrubbed)
- **Uptime & Public Status Page:** UptimeRobot Free (`https://stats.uptimerobot.com/S1C13JotWo`)

## What To Do When a Free-Tier Limit Is Hit
1. **Render Free 750 hours/month or 15-min Sleep:** UptimeRobot pings `/api/v1/health` every 5 min. If Render sleeps, the frontend `ServerWakeBanner` displays an auto-retrying wake notice (~45–60s). If 750 hours/mo are exhausted across 2 services, pause Staging on Render dashboard until month reset.
2. **Render 512 MB RAM OOM:** Worker concurrency is capped at `max_workers=1`, `OMP_THREAD_LIMIT=1`, `MALLOC_ARENA_MAX=2`, PDF pages capped at `10`, upload size capped at `5 MB`, and `Image.MAX_IMAGE_PIXELS = 25_000_000`.
3. **Supabase Storage 1 GB Limit:** 30-day auto-retention cleanup (`cleanup_expired_documents_sync`) removes expired files automatically, and per-user storage is capped at `50 MB`.
4. **Neon 100 CU-hours/month or 1 GB Limit:** Neon auto-suspends after 5 min idle. Purge staging data or rotate retention to 14 days if storage nears 800 MB.
5. **Brevo 300 emails/day Limit:** Non-critical notifications log failure cleanly; switch `RESEND_API_KEY` in Render env vars as instant fallback.
6. **Provider Disappears:** Every external dependency (`StorageService`, `NotificationService`, `VerificationProvider`, `rate_limit.py`) is behind an adapter interface configurable via env vars.

## Automated Daily Backup & Restore Procedure
- GitHub Actions workflow `.github/workflows/daily-backup.yml` runs daily at 02:00 UTC (`pg_dump` -> `openssl aes-256-cbc -pbkdf2` -> Supabase S3 `backups/`).
- **Restore Command:**
  ```bash
  openssl enc -d -aes-256-cbc -pbkdf2 -in backup-YYYYMMDD.dump.enc -out backup.dump -pass env:BACKUP_ENCRYPTION_KEY
  pg_restore --clean --if-exists --no-owner -d "$TARGET_DATABASE_URL" backup.dump
  ```
