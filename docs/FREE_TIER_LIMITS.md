# ScholarFlow — Free-Tier Limits Registry (Rs 0 Stack)

> Checked: **2026-12-01** against official provider pricing/documentation pages. Total monthly spend: **Rs 0 ($0.00)**.

| Layer | Provider & Plan | Card Required? | Current Free-Tier Limits | What Happens When Limit Is Hit | Official URL |
|---|---|---|---|---|---|
| **Frontend** | **Vercel Hobby** | No | 100 GB Fast Data Transfer/mo, 10 GB Fast Origin Transfer/mo, 1M requests/mo, 1M function invocations/mo, 4 CPU-hrs/mo, 100 deployments/day, single user | Deployments/traffic pause until 30-day cycle resets; no overage billing | https://vercel.com/pricing |
| **Backend + OCR Worker** | **Render Free Web Service (Docker)** | No | $0/mo, **750 free instance hours/mo**, **512 MB RAM**, 0.1 CPU, ephemeral filesystem | Sleeps after **15 min** inactivity (~45–60s cold start). OOM kill if RAM > 512 MB (mitigated via Tesseract-only + `max_workers=1` + page-by-page PDF) | https://render.com/pricing |
| **Database (Prod + Staging)** | **Neon Free** | No | $0/mo, 100 projects, **10 branches** (used for `staging`), **1 GB storage/project**, **100 CU-hours/mo**, 5 GB egress/mo, autoscales up to 2 CU (~8 GB RAM) | Scales to zero after 5 min inactivity; operations pause/throttle if CU-hours or 1 GB storage exceeded | https://neon.tech/pricing |
| **Object Storage (S3)** | **Supabase Storage Free** | No | $0/mo, **1 GB file storage**, 50 MB max upload size, 5 GB cached egress/mo | Uploads rejected above 1 GB; free project pauses after 7 days of zero API activity | https://supabase.com/pricing |
| **Rate Limit / Cache** | **Upstash Redis Free** | No | $0/mo, **250 MB storage**, **500,000 commands/mo**, 10 GB bandwidth/mo, 1 database | Commands rejected until monthly reset; ScholarFlow falls back gracefully to in-memory rate limiting | https://upstash.com/pricing |
| **Email** | **Brevo Free** | No | $0/mo, **300 emails/day** (9,000/mo), no custom domain required | Emails pause until daily reset; app logs failed notification | https://www.brevo.com/pricing/ |
| **Bot Protection** | **Cloudflare Turnstile Free** | No | $0/mo, **unlimited verification requests**, 20 widgets/account, 10–15 hostnames/widget, 7-day analytics | Cannot add >20 widgets or >15 hostnames per widget | https://www.cloudflare.com/application-services/products/turnstile/ |
| **Error Tracking** | **Sentry Developer Free** | No | $0/mo, 1 user, **5,000 errors/mo**, 5M spans, 50 replays, 5 GB logs, 30-day retention | Incoming error events dropped (`429`) until next billing cycle | https://sentry.io/pricing/ |
| **Uptime & Status Page** | **UptimeRobot Free** | No | $0/mo, **50 monitors**, **5-minute check interval**, **1 public status page**, 5 email integrations, 3-month log retention | No faster than 5-min checks; SMS/Slack integrations unavailable | https://uptimerobot.com/pricing/ |
| **CI/CD & Security** | **GitHub Actions (Public/Private)** | No | 2,000 free CI minutes/mo on private repos (unlimited on public repos), Dependabot, CodeQL | Workflows queue/pause until monthly minute reset | https://github.com/pricing |
| **Rejected: HF Spaces Docker** | **Hugging Face Spaces** | N/A | API returned `402 Payment Required`: *"hosting Gradio and Docker Spaces on free cpu-basic requires a PRO subscription"* (checked 2026-12-01) | Blocked without paid PRO subscription | https://huggingface.co/pricing |
| **Rejected: Koyeb Free** | **Koyeb Starter/Free** | **Yes** | 512 MB RAM, 0.1 vCPU, but requires credit card with **$29 pre-authorization hold** | Violates Rule 0.3 (zero card) | https://www.koyeb.com/pricing |
| **Previous Host (Temp)** | **Railway Trial → Free** | No | Trial: $5 one-time credit or 30 days. Post-trial Free: $1/mo credit, 3 services max, 0.5 GB RAM/service, 0.5 GB volume, sleeps after 5–10 min idle | Deployments stop when $5 trial ends unless moved to Render + Neon + Supabase | https://railway.com/pricing |

## Why We Rejected Alternatives
- **Cloudflare R2:** Demanded a credit/debit card on file even for the $0 free tier (violates Rule 0.3). Replaced with **Supabase Storage Free** (no card required).
- **Render Free Web Service:** 512 MB RAM and 0.1 CPU (too tight for OpenCV + Tesseract + Poppler PDF processing under concurrent uploads), and Render Free Postgres expires after 30 days. Replaced with **Hugging Face Spaces Docker (16 GB RAM)** + **Neon Free Postgres (permanent)**.
- **Railway:** $5 trial expires after 30 days/exhaustion, and post-trial Free plan caps at 0.5 GB RAM and 3 services (cannot fit backend + worker + Postgres + Redis + MinIO). Keeping Railway only temporarily during migration and moving permanently to HF Spaces + Neon + Supabase.
