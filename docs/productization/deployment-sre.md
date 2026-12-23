# Deployment, backup, and SRE operating model

## Supported staged topology

The repo's recommended managed deployment is:

| Component | Service | Boundary / durability |
| --- | --- | --- |
| Web UI | Next.js on Vercel | HTTPS; distinct preview/staging/production projects and domains; public API URL is environment-scoped. |
| HTTP and WebSocket API | Django ASGI on Cloud Run | Public HTTPS only through Cloud Run ingress; explicit `ALLOWED_HOSTS`, HTTPS CORS/CSRF origins, secure cookies, and separate Secret Manager values. Readiness checks DB availability. |
| Job executor | Celery worker on Cloud Run | Authenticated/no public invocation; minimum one always-on instance because Redis pull queues do not wake a scale-to-zero worker. Bounded max instances and per-worker concurrency. SIGTERM is delegated to Celery via exec. |
| Scheduler | Separate Celery beat Cloud Run service | One always-on instance to avoid missed schedules or duplicate schedulers. |
| Database | Managed PostgreSQL (Neon/Supabase currently documented) | TLS pooled connection; never publish a database port from app infrastructure. Enable provider PITR and backups on each environment. |
| Broker/cache | Managed Redis (Upstash currently documented) | TLS URL; configure persistence/backup where available. Do not publish Redis port. Queue durability is not database durability; reconcile pending runs after worker restarts. |
| Files | Managed object storage, if enabled | Private bucket/container, server-side encryption, retention/lifecycle policy and scoped service identity. Keep upload credentials out of browser bundles. |
| Secrets | GCP Secret Manager | Runtime service identity has accessor rights only to that environment's secrets. CI carries secret references, not secret values. |

Production and staging use separate service names, database URLs, Redis endpoints, frontend domains, OAuth callback URLs, signing/encryption keys, and billing modes. Staging connectors must be fake/sandbox. The staging deploy script uses Secret Manager names prefixed `staging-`; production uses the unsuffixed secret set. No production database or Redis port is bound to a public host. TLS is terminated by Vercel/Cloud Run; managed database and Redis connections use TLS. For a private network boundary, add provider-supported private connectivity/VPC egress before regulated or high-volume production use; current Neon/Upstash endpoints are managed TLS services reachable through outbound internet.

## Deploy gates and rollback

1. Build a SHA-addressed image and push to Artifact Registry. `.gcloudignore` excludes local env files and build outputs from upload.
2. Execute the one-off migration Cloud Run Job. Schema migrations must be additive and compatible with both the current and candidate app revision. Destructive migrations are a separate later release after old workers/API revisions are gone and backups are verified.
3. Deploy the candidate API without default traffic and attach the `release-candidate` tag. Deploy the worker and single beat service using the same image. The worker has minimum one instance and always allocated CPU; this costs more than scale-to-zero but makes pull-queue progress independent of HTTP traffic.
4. Hit the tagged candidate's `/health/ready/`. If readiness fails, Cloud Build stops before routing traffic. An existing API gets a 5% candidate / 95% prior-revision canary. The first bootstrap is 100% after readiness because no prior revision exists.
5. Observe run completion integrity, failed/retried ratio, queue delay, event freshness, provider errors, task backlog and billing for at least 15 minutes (initial operating window; tune from measured traffic). An authorized operator separately runs `promote-cloudrun-canary.sh`, which repeats readiness and requires typed confirmation. Configure production Cloud Build triggers with approval required; do not use direct `gcloud builds submit` for production outside the authorized operator wrapper.
6. To rollback, run `rollback-cloudrun.sh` with the reviewed prior healthy revision ID; the script validates the revision and requires typed confirmation. Keep the prior revision and image available. Database rollback is not automatic: additive migrations remain forward-compatible; restore only via the isolated restore drill after incident command approval.

Initial staging: create independent `staging-*` Secret Manager values and run `bash deploy/gcp/deploy-staging.sh`. The service names are `multi-agent-api-staging`, `multi-agent-worker-staging`, and `multi-agent-beat-staging`; the staging migration job is separate. The candidate pipeline smoke checks readiness, but a full document/demo/signup/approval/effect-deny workflow and provider-failure check must be run before production promotion.

## Health, alerts, SLOs, and recovery objectives

`/health/live/` indicates process liveness only. `/health/ready/` checks DB connectivity and required tables. Worker/beat `/` probe listeners report process presence, not queue health; operator diagnostics must also inspect Celery heartbeats, oldest queue age, active/reserved jobs, retries, and stuck durable run records.

Proposed initial buyer-facing objectives (not measured yet):

| Signal | Proposed objective | Alert action |
| --- | --- | --- |
| Completed-run integrity | 99.5% of accepted runs reach a durable terminal state within 30 minutes, monthly; exclude explicitly cancelled runs. | Page on-call dashboard owner if a terminal-state reconciliation gap lasts 5 minutes or completion error budget is burning. |
| Queue delay | 95% of accepted jobs begin within 2 minutes under the configured quota. | Investigate oldest queue age and worker heartbeat; add capacity only within tenant quotas and cost ceiling. |
| Event freshness | 99% of durable run events visible to a reconnecting client within 10 seconds. | Check event persistence, DB lag and websocket reconnect path. |
| Failed/retried ratio | Alert if provider/system failures exceed 5% over 15 minutes after excluding explicit policy denials. | Check provider circuit state, rate limits and error budget; degrade to queued/retry or a truthful failure. |
| Recovery point/time | Initial target: RPO <= 24h and RTO <= 4h for standard buyer data. | Verify provider backup/PITR tier meets RPO. Measure RTO in quarterly restore drill; do not advertise until measured. |

These are proposed launch objectives, not observed baselines or contractual SLOs. Record p50/p95/p99 latency, queue wait, restart recovery, backlog drain rate and cost per completed run during staging/load tests before tightening. Alerts are in-app/operator dashboard only until an on-call route is configured. Retain sanitized operational metrics for 30 days initially; customer run/artifact/audit retention follows the separately documented workspace retention policy and legal holds.

## Backups and restore drill

1. Provision a dedicated private GCS bucket per environment with uniform bucket-level access, public access prevention, a customer-managed encryption key if required, object versioning, and a locked retention policy. Proposed retention: daily backups 35 days, monthly snapshots 12 months; confirm applicable customer/legal requirements before enabling deletion lifecycle.
2. Enable managed Postgres PITR at the provider tier that satisfies the selected environment RPO. Keep database credentials in Secret Manager. No backup bucket is created by the backup script.
3. From an authorized operator session, load `DATABASE_URL` from Secret Manager without echoing it, set `BACKUP_BUCKET` and `BACKUP_ENVIRONMENT`, and run `bash deploy/gcp/backup-managed-postgres.sh`. It writes a custom-format dump in a mode-700 temp directory, uploads the dump and SHA-256 to the environment prefix, and removes the local temporary directory on exit. Confirm provider backups and GCS retention independently; this export is a second recovery path, not PITR.
4. Provision a new empty staging database named `phase24_restore_drill` and use its URL as `DATABASE_URL`. Select a backup object. Set `BACKUP_ENVIRONMENT=staging`, `RESTORE_CONFIRMATION=RESTORE_TO_FRESH_STAGING_DATABASE`, `BACKUP_BUCKET`, and `BACKUP_OBJECT`; run `bash deploy/gcp/restore-drill-postgres.sh`. The script verifies the checksum, exact staging DB name, and that the target has no user tables before restoring. Run migrations, `/health/ready/`, row-count/sentinel checks and document workflow replay; measure elapsed time and resulting RPO. Never point the restore drill at production.
5. Record drill operator, source object, SHA-256, target environment, duration, table/sentinel checks, defects and cleanup. Test PITR to a fresh isolated database through the managed provider separately: provider access is not available in this repo session.

Local SQL backup commands must not be run against production unless a change ticket authorizes it. Dumps can contain personal/customer data. Restrict bucket access, use short-lived credentials, mask connection strings, and follow retention/legal deletion policy.

## Cost and scaling limits

Main cost drivers are Vercel build/runtime and bandwidth; Cloud Run always-on worker/beat CPU+memory; managed Postgres storage, compute, connections and PITR; Redis memory, persistence and throughput; object storage egress/retention; model/provider tokens; and log retention. Current Cloud Build defaults bound API to at most two 2-vCPU/2-GiB instances, worker to at most two one-concurrency instances and beat to one instance. These are conservative starting caps, not capacity claims. At least one worker and beat instance incur idle cost. Raise quotas only after load tests, queue-age observation and per-tenant billing controls. Budget ceiling and provider price are workspace/region-specific and have not been configured in the repo.

## Incident actions

- **Bad release:** stop canary promotion; route to the prior healthy API revision using the rollback script. Keep worker compatibility in mind; roll API/worker/beat to the same known-good image where task contracts changed. Disable risky feature flags. Do not reverse a schema migration blindly.
- **Worker crash/backlog:** confirm Redis availability and queue age, check durable run states for unacknowledged/in-progress jobs, inspect worker termination reason, restart worker, and reconcile each stranded run against the effect ledger before replay. The current agent dispatcher intentionally does not reset `IN_PROGRESS` rows automatically because a worker may have completed an external effect before dying. This avoids blind duplicate writes but means a human recovery decision is needed until a lease/reconciliation protocol and kill-worker test are implemented.
- **Credential exposure:** revoke the affected secret/version and provider key, rotate in Secret Manager, redeploy, invalidate sessions where needed, inspect audit events and notify incident owner. Do not paste keys into build output or tickets.
- **Data loss:** preserve incident logs and audit checkpoints, choose PITR point with incident lead, restore to isolated environment first, validate integrity and tenant boundaries, then approve controlled cutover. Follow disclosure/privacy runbooks.
- **Capacity/provider incident:** circuit-break failing provider, apply tenant quotas/backpressure, preserve queued jobs and show truthful degraded state. Do not raise retries without a cost ceiling.
