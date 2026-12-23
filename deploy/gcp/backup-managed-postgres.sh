#!/usr/bin/env bash
# Stream a custom-format Postgres dump to a pre-provisioned, retention-locked GCS bucket.
# Requires pg_dump, Python, gcloud auth, DATABASE_URL, BACKUP_BUCKET (gs://...), BACKUP_ENVIRONMENT.
set -euo pipefail
umask 077
: "${DATABASE_URL:?Set DATABASE_URL from Secret Manager in the operator shell}"
: "${BACKUP_BUCKET:?Set BACKUP_BUCKET to the approved gs:// backup bucket}"
: "${BACKUP_ENVIRONMENT:?Set BACKUP_ENVIRONMENT to staging or production}"
if [[ "${BACKUP_ENVIRONMENT}" != "production" && "${BACKUP_ENVIRONMENT}" != "staging" ]]; then
  echo "BACKUP_ENVIRONMENT must be production or staging" >&2
  exit 2
fi
command -v pg_dump >/dev/null || { echo "pg_dump is required" >&2; exit 2; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 2; }
command -v gcloud >/dev/null || { echo "gcloud is required" >&2; exit 2; }

work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT
python3 "$(dirname "$0")/write-pg-service.py" "$work_dir/pg_service.conf"
export PGSERVICEFILE="$work_dir/pg_service.conf" PGSERVICE=phase24
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
archive="${BACKUP_ENVIRONMENT}-${stamp}.dump"
pg_dump --format=custom --no-owner --no-acl --dbname="service=phase24" --file="$work_dir/$archive"
sha256sum "$work_dir/$archive" > "$work_dir/$archive.sha256"
gcloud storage cp --no-clobber "$work_dir/$archive" "$BACKUP_BUCKET/$BACKUP_ENVIRONMENT/$archive" >/dev/null
gcloud storage cp --no-clobber "$work_dir/$archive.sha256" "$BACKUP_BUCKET/$BACKUP_ENVIRONMENT/$archive.sha256" >/dev/null
echo "Backup uploaded: $BACKUP_BUCKET/$BACKUP_ENVIRONMENT/$archive"
echo "SHA-256: $(cut -d ' ' -f 1 "$work_dir/$archive.sha256")"
