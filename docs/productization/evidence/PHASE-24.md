# PHASE: 24 / Deployment, Backup, and SRE

**STATUS:** BLOCKED — release/backup procedures and local configuration checks are implemented, but the mandatory controlled non-production deploy/rollback/restore demonstration is BLOCKED because Docker Engine and `gcloud` access are unavailable in this environment.

## BASELINE

- commit: not recorded; shared workspace includes ongoing changes from earlier phases.
- runtime: Next.js frontend; Django ASGI API; Celery worker and beat; managed deployment target documented as Vercel + Cloud Run + managed PostgreSQL + managed Redis.
- selected paths: `deploy/gcp/`, `backend/Dockerfile`, `backend/entrypoint.sh`, `docker-compose.yml`, `docker-compose.prod.yml`, `backend/backend/settings.py`.
- assumptions: managed GCP services remain the chosen target. Standard-buyer objectives in the SRE doc are initial proposals, not contractual or measured SLOs.

## CHANGES

- files: `.gcloudignore`; `deploy/gcp/cloudbuild.yaml`; staging, production confirmation, promotion, rollback, database backup and isolated restore scripts; `deploy/gcp/write-pg-service.py`; hardened Compose secrets/network exposure; host Redis mapping set to 6382; `deploy/gcp/README.md`; `docs/productization/deployment-sre.md`.
- migrations: no schema migration added. Cloud Build now runs a one-off migration Job before deployment; app startup no longer runs migrations in Cloud Run. Migration compatibility remains an operator review gate.
- API contracts: readiness `/health/ready/`; liveness `/health/live/`. Candidate readiness is checked on the tagged release revision before traffic shift. Worker and beat use their process probe listeners.
- UI routes: no frontend route change. Vercel is independently deployed; staging must use an independent domain and API URL.
- flags: worker min instances 1/max 2 and beat exactly 1; API max 2. Existing Cloud Run service moves to 5% candidate after smoke. Explicit interactive promotion is separate. Production CLI wrapper requires typed `DEPLOY PRODUCTION`; staging uses `staging-*` secret names.

## VERIFICATION

| Command | Outcome | Notes |
| --- | --- | --- |
| `docker compose -f docker-compose.prod.yml config --quiet` with fake local-only required values | PASS | Compose parsed. Warning: legacy `version` field is obsolete; optional Cloudflare token is unset. No configuration output (which could contain interpolated secrets) was emitted. |
| `docker compose -f docker-compose.yml config --quiet` | PASS | Compose parsed; emits the same obsolete version and optional Cloudflare-token warnings. Dev Redis host mapping now uses 6382 -> container port 6379. |
| `python -c "import yaml; d=yaml.safe_load(open('deploy/gcp/cloudbuild.yaml',encoding='utf-8')); print(...)"` | PASS | Cloud Build YAML parses and contains 10 release steps, including an open-canary guard, separate migration job, tagged readiness smoke and canary shift. The first parse exposed an invalid flow-sequence expression; it was corrected and rechecked. |
| `python -m py_compile deploy/gcp/write-pg-service.py` | PASS | libpq connection settings helper compiles. |
| `node node_modules/typescript/bin/tsc --noEmit` (frontend) | PASS | Frontend type check passed with the new `/api/health` route. |
| Static assertions for `USER app`, `USER nextjs`, migration gate, `--no-traffic`, open-canary guard and minimum worker instance | PASS | Confirms the checked-in image/release configuration contains the expected controls; does not build/run containers. |
| `python -c ... write-pg-service.py` with a fake local PostgreSQL URL | PASS | Host, port, DB name, percent-decoded password and TLS mode parsed into a private temp service file; test printed no URI/password. |
| `python ... manage.py test agents.tests_health_views --verbosity 2 --noinput` (temporary test URL config, in-memory SQLite, `REDIS_URL=redis://127.0.0.1:6382/0`) | PASS | 3 tests passed: liveness and sanitized DB/cache readiness/health failures. Django system checks reported no issues. |
| `docker compose -f docker-compose.prod.yml config --format json | python -c ...` | PASS | Asserted PostgreSQL and Redis services have no published host ports. |
| `bash -n deploy/gcp/{backup-managed-postgres,restore-drill-postgres,deploy-staging,promote-cloudrun-canary,rollback-cloudrun,deploy-cloudrun}.sh` | BLOCKED | Bash resolves to WSL launcher but WSL returned `E_ACCESSDENIED`; shell syntax check could not run. |
| `docker version --format 'client={{.Client.Version}} server={{.Server.Version}}'` | BLOCKED | Client exists; Docker Desktop Linux engine named pipe is unavailable (`permission denied`), so image builds, container probes, migration and worker termination tests could not run. |
| `gcloud version` | BLOCKED | `gcloud` is not installed; staging deployment, managed Postgres backup/PITR and restore cannot be exercised here. |
| PostgreSQL concurrency/load test and task interruption/recovery test | NOT RUN | No isolated staging database, Cloud Run worker or test harness endpoint is available in this environment. |

- browser proof: not applicable to this infrastructure change. Actual public API/frontend health is not verified in this phase. The frontend Docker probe now calls the minimal `/api/health` route; Django liveness/readiness failures return generic text without dependency URLs.
- test executed vs suggested: Compose and YAML parse checks ran. Real container build, migration on staging, HTTPS/health probes, Cloud Run canary, rollback, backup/restore/PITR, load/concurrency and worker kill/recovery remain unexecuted.

## SECURITY

- authz/tenant tests: no tenant authorization code changed. Staging and production are separated by service names and separate Secret Manager/database/Redis inputs; staging deploy script never selects production secrets.
- threat mitigations: Docker prod template no longer binds Postgres/Redis to host ports and refuses weak default DB/Redis/app secrets; runtime `ALLOWED_HOSTS`, HTTPS CORS and CSRF origins must be explicit. Django production settings already set secure session/CSRF cookies and trusted proxy protocol. `.gcloudignore` excludes env files. Runtime receives Secret Manager references; CI should not receive values. Migration is single-job, not a racing API startup. Worker/beat stay warm; queue remains Redis-backed. Backup and restore utilities use restricted env-specific paths, mode-0600 temp libpq service credentials and checksum verification; restore requires a fresh staging target named `phase24_restore_drill`, verifies it contains no user tables, and requires exact confirmation. Backend and frontend Dockerfiles already run their production application processes as non-root users.
- remaining risks: Cloud Build production approval is a trigger/IAM configuration, not enforced by the YAML submitted from this repo; direct production commands must remain restricted to the confirmation wrapper. Managed Postgres/Redis providers currently use TLS public endpoints; private egress is not configured. Cloud Run worker process health endpoint proves listener/process only, not queue progress or task recovery. Agent tasks remain durably marked `IN_PROGRESS` after worker loss and intentionally are not reset automatically because an external effect may already have occurred; manual effect-ledger reconciliation is required. Automatic lease recovery and kill-worker recovery are not implemented or tested. No actual secrets, service accounts, bucket retention locks, PITR policy, rate-limit/load test, or audit of CI log redaction was verified. Compose prod deployment still depends on a real TLS reverse-proxy config and is not the chosen managed platform path.

## OPERATIONS

- deployment: Vercel → Cloud Run API/worker/beat → managed Postgres/Redis. The release build migrates once, deploys candidate without traffic, checks readiness, then shifts an existing service to 5%. The promotion script requires health and typed operator confirmation. Production trigger must be approval-gated by an authorized operator; staging uses separate services and secrets.
- migration: execute one Cloud Run Job before application traffic. Only additive, backward-compatible changes are allowed during mixed revision rollout; test migration on staging first. No migration was applied in this phase.
- rollback: `deploy/gcp/rollback-cloudrun.sh` validates a chosen healthy prior revision, asks typed confirmation, and routes traffic there. Schema rollback/restore is a separate incident decision; no destructive reverse migration is automated.
- monitoring: proposed signals and objectives, initial RPO/RTO, retention, incident response, cost drivers and scaling ceilings are in `docs/productization/deployment-sre.md`. Targets are unmeasured. Always-on worker and beat add baseline cost.

## UNVERIFIED

- environmental restrictions: Docker daemon and GCP CLI/access missing; no production credentials were read or used. No public host known/checked.
- dependencies: operators must provision distinct staging/prod secrets, Postgres/Redis, Vercel environment variables, storage bucket with encryption/retention, and provider PITR. Backup tools need compatible `pg_dump`/`pg_restore`, Python 3 and `gcloud`.
- manual checks: create staging resources; deploy with `deploy-staging.sh`; run sample document, approval-deny, failed-provider and workspace isolation flows; test HTTP/WebSocket health; kill worker mid-run and reconcile run ledger/side effects; load test within tenant quotas/cost ceilings; create backup; restore to fresh staging and check sentinels/tenant scope and elapsed time; test API rollback and audit events; verify public TLS host. Set measured SLO baselines before promising them.

## NEXT

- Mandatory acceptance gate: **BLOCKED** until a controlled non-production deploy, migration, worker-kill recovery, backup restore/PITR, rollback, and production credential/approval configuration are demonstrated.
- next action: enable Docker Desktop/WSL, install/authenticate `gcloud` with a staging-only project/account, provision staging-specific secrets/data/bucket, run all unverified checks, record restore duration/RPO and measured baselines, then obtain an authorized production-trigger approval review. Do not claim deployment or recovery readiness before these drills pass.
