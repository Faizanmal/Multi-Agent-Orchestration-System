# GCP Cloud Run deploy (recommended)

**Stack**

| Layer | Service |
|-------|---------|
| Frontend | Vercel |
| API | Cloud Run (`multi-agent-api`) |
| Celery worker | Cloud Run (`multi-agent-worker`) |
| Celery beat | Cloud Run (`multi-agent-beat`) |
| Postgres | Neon or Supabase |
| Redis | Upstash (`rediss://`) |

No Cloud SQL, Memorystore, or VPC connector required.

---

## 1. Create managed data stores

### Neon or Supabase
1. Create a project.
2. Copy the **pooled** Postgres URL (include `?sslmode=require`).
3. Example: `postgresql://user:pass@ep-….neon.tech/neondb?sslmode=require`

### Upstash
1. Create a Redis database.
2. Copy the **Redis URL** (`rediss://default:…@….upstash.io:6379`).
3. Use the **same URL** for `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND` (Upstash is DB `0` only).

### Vercel
1. Deploy `frontend/` (Root Directory = `frontend`).
2. Note the URL: `https://your-app.vercel.app` (set API env vars in step 4).

#### Public route / 404 release check

The Next.js application is `frontend/` (`frontend/src/app/page.tsx` owns `/`). In the Vercel project settings, set **Root Directory** to `frontend` (not the repository root or `frontend/frontend`), enable including root files, use the Next.js framework, `npm ci` for install and `npm run build` for build. Let Vercel choose the Next.js output directory. `frontend/vercel.json` records the framework and commands; it cannot set the Vercel project Root Directory.

After saving the project setting, redeploy and verify the exact production domain and deployment preview return HTTP 200 for `/`, `/demo`, and `/documentation`, plus 200 for their referenced JS/CSS assets. Verify the demo API at `/workflow-builder/public-demo/invoice/` returns a truthful synthetic result or a non-success availability response. Do not mark the public gate passed from `next build` alone. The exact production domain is not committed in this repository; enter the Vercel domain in the Phase 23 evidence report before release.

---

## 2. Configure secrets locally

```bash
cp deploy/gcp/.env.cloudrun.example deploy/gcp/.env.cloudrun
# Edit: GOOGLE_CLOUD_PROJECT, SECRET_KEY, DATABASE_URL, REDIS_URL,
#       FRONTEND_URL, CORS_*, GROQ_API_KEY, etc.
```

---

## 3. Deploy API + worker

```bash
export GOOGLE_CLOUD_PROJECT=your-project-id
# gcloud auth login   # if needed
bash deploy/gcp/deploy-cloudrun.sh
```

The production script requires an interactive `DEPLOY PRODUCTION` confirmation. For CI, configure a protected production Cloud Build trigger with **approval required**, restricted submitter IAM and the production-only Secret Manager bindings. Do not run an unapproved direct build submit against production.

This will:
- Enable Cloud Run / Cloud Build / Artifact Registry / Secret Manager
- Push secrets from `.env.cloudrun`
- Build the backend image
- Deploy **API** (`SERVICE_ROLE=web`, min=0, max=1, public HTTPS)
- Run one migration Cloud Run Job before app rollout. Migrations must be additive and compatible with the old app revision.
- Deploy API tagged `release-candidate` without direct traffic, then run `/health/ready/` against that exact revision.
- Deploy **worker** (`SERVICE_ROLE=worker`, min=1, max=2, CPU always allocated) and **beat** (`SERVICE_ROLE=beat`, exactly one always-on instance).
- Shift an existing API deployment to 5% canary only after readiness. The bootstrap revision gets 100% because there is no prior healthy revision.

The canary stays at 5% after Cloud Build completes. Observe the error, queue and completion signals for at least 15 minutes, then use `promote-cloudrun-canary.sh` for an explicitly approved 100% promotion. `rollback-cloudrun.sh` routes back to a named prior revision. The API deploy enables the stateless synthetic document demo by default (`PUBLIC_DOCUMENT_DEMO_ENABLED=true`). Set this to `false` to disable it.

The API can scale to zero. The worker and beat stay warm because a Redis pull queue does not wake a scale-to-zero worker; account for their idle cost. Staging uses separate `staging-*` secrets and named services:

```bash
bash deploy/gcp/deploy-staging.sh
```

Create the staging database, Redis, fake/sandbox provider keys, frontend domain, and `staging-*` Secret Manager values before running it. Staging and production must not share DB/Redis endpoints, signing keys, OAuth callbacks, or billing mode. The staging release check is readiness-only; separately run the document workflow, approval-deny, provider-failure and tenant-isolation smoke tests before production approval.

---

## 4. Wire Vercel ↔ Cloud Run

After deploy, script prints `API_URL` like `https://multi-agent-api-xxxxx-uc.a.run.app`.

**Vercel → Project → Settings → Environment Variables**

| Name | Value |
|------|--------|
| `NEXT_PUBLIC_API_URL` | `https://multi-agent-api-xxxxx-uc.a.run.app` |
| `NEXT_PUBLIC_WS_URL` | `wss://multi-agent-api-xxxxx-uc.a.run.app` |

Redeploy the frontend.

**Backend `.env.cloudrun` (then re-run secrets + build once)**

```env
ALLOWED_HOSTS=multi-agent-api-xxxxx-uc.a.run.app,.run.app
FRONTEND_URL=https://your-app.vercel.app
CORS_ALLOWED_ORIGINS=https://your-app.vercel.app
CSRF_TRUSTED_ORIGINS=https://your-app.vercel.app,https://multi-agent-api-xxxxx-uc.a.run.app
```

```bash
bash deploy/gcp/setup-secrets.sh
gcloud builds submit --config=deploy/gcp/cloudbuild.yaml
```

---

## 5. Verify

```bash
curl https://YOUR-SERVICE.run.app/health/live/
curl https://YOUR-SERVICE.run.app/health/ready/
# Expect: {"alive": true, ...}
```

Open the Vercel app → login / chat.

---

## Sizing & cost (ballpark)

| Setting | Default in `cloudbuild.yaml` |
|---------|------------------------------|
| API min / max | 0 / 1 |
| Worker min / max | 1 / 2 |
| Beat min / max | 1 / 1 |
| Memory / CPU | 2Gi / 2 |

Idle cost is mostly Neon/Supabase/Upstash free tiers + tiny Cloud Run usage.  
One always-on worker and beat improve pull-queue continuity but incur idle CPU/memory charges. Measure provider prices for the selected region; the earlier $25–55/month estimate is not a verified current quote.

## Backup, restore and rollback

Follow [the deployment and SRE operating model](../../docs/productization/deployment-sre.md) for environment isolation, proposed SLO/RPO/RTO, retention, cost drivers and incident actions. Provision private, retention-protected, environment-specific backup buckets before use.

```bash
# Authorized operator only; export DATABASE_URL from Secret Manager without echoing it.
BACKUP_ENVIRONMENT=staging BACKUP_BUCKET=gs://YOUR_PRIVATE_BUCKET bash deploy/gcp/backup-managed-postgres.sh

# Restore only to a fresh isolated staging database; set the target DATABASE_URL,
# BACKUP_BUCKET, BACKUP_OBJECT, BACKUP_ENVIRONMENT=staging and exact confirmation.
bash deploy/gcp/restore-drill-postgres.sh

# Production promotion requires an observation window and an interactive approval.
CLOUD_RUN_SERVICE=multi-agent-api bash deploy/gcp/promote-cloudrun-canary.sh

# Select and verify a previously healthy revision before this asks for confirmation.
CLOUD_RUN_SERVICE=multi-agent-api ROLLBACK_REVISION=multi-agent-api-REVISION bash deploy/gcp/rollback-cloudrun.sh
```

The scripts are not evidence of a completed backup or restore. Record the selected object/checksum, restore elapsed time, row/sentinel checks, provider PITR drill and cleanup in the phase report.

---

## Useful commands

```bash
# Logs
gcloud run services logs read multi-agent-api --region=us-central1 --limit=50
gcloud run services logs read multi-agent-worker --region=us-central1 --limit=50

# Update only secrets
bash deploy/gcp/setup-secrets.sh

# Delete
gcloud run services delete multi-agent-api --region=us-central1 --quiet
gcloud run services delete multi-agent-worker --region=us-central1 --quiet
```

---

## Optional: Compute Engine VM

If you prefer one VM with Docker Compose (Postgres/Redis on-box), see the older scripts:
`create-instance.sh`, `vm-setup.sh`, `docker-compose.gce.yml`.
That path does **not** give free HTTPS without a domain.
