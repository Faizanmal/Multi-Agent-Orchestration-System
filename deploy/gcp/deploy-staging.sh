#!/usr/bin/env bash
# Deploy to isolated Cloud Run staging services using staging-* Secret Manager values.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
: "${GOOGLE_CLOUD_PROJECT:?Set GOOGLE_CLOUD_PROJECT}"
REGION="${GCP_REGION:-us-central1}"
REPO="${ARTIFACT_REGISTRY_REPO:-multi-agent}"
gcloud config set project "$GOOGLE_CLOUD_PROJECT" >/dev/null
cd "$ROOT"
gcloud builds submit --config=deploy/gcp/cloudbuild.yaml \
  --substitutions="_REGION=${REGION},_REPO=${REPO},_SERVICE=multi-agent-api-staging,_WORKER_SERVICE=multi-agent-worker-staging,_BEAT_SERVICE=multi-agent-beat-staging,_MIGRATION_JOB=multi-agent-migrate-staging,_SECRET_PREFIX=staging-,_MIN_INSTANCES=0,_MAX_INSTANCES=2,_WORKER_MIN_INSTANCES=1,_WORKER_MAX_INSTANCES=2"
