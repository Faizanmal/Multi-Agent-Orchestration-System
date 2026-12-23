#!/usr/bin/env bash
# Restore a selected archive into a fresh, isolated non-production database.
# Requires pg_restore, Python, gcloud auth, DATABASE_URL for the fresh target, BACKUP_BUCKET,
# BACKUP_OBJECT (object path relative to bucket), BACKUP_ENVIRONMENT=staging and an
# explicit RESTORE_CONFIRMATION=RESTORE_TO_FRESH_STAGING_DATABASE.
set -euo pipefail
umask 077
: "${DATABASE_URL:?Set DATABASE_URL for a fresh staging restore target}"
: "${BACKUP_BUCKET:?Set BACKUP_BUCKET to the approved gs:// backup bucket}"
: "${BACKUP_OBJECT:?Set BACKUP_OBJECT to the selected archive path}"
if [[ "${BACKUP_ENVIRONMENT:-}" != "staging" || "${RESTORE_CONFIRMATION:-}" != "RESTORE_TO_FRESH_STAGING_DATABASE" ]]; then
  echo "Restore drill is restricted to a fresh staging target; set BACKUP_ENVIRONMENT=staging and the exact RESTORE_CONFIRMATION" >&2
  exit 2
fi
command -v pg_restore >/dev/null || { echo "pg_restore is required" >&2; exit 2; }
command -v psql >/dev/null || { echo "psql is required" >&2; exit 2; }
command -v python3 >/dev/null || { echo "python3 is required" >&2; exit 2; }
command -v gcloud >/dev/null || { echo "gcloud is required" >&2; exit 2; }

work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT
python3 "$(dirname "$0")/write-pg-service.py" "$work_dir/pg_service.conf"
export PGSERVICEFILE="$work_dir/pg_service.conf" PGSERVICE=phase24
target_db="$(python3 -c 'import os; from urllib.parse import urlparse; print(urlparse(os.environ["DATABASE_URL"]).path.lstrip("/"))')"
if [[ "$target_db" != "phase24_restore_drill" ]]; then
  echo "Restore drills require a fresh staging database named phase24_restore_drill" >&2
  exit 2
fi
gcloud storage cp "$BACKUP_BUCKET/$BACKUP_OBJECT" "$work_dir/restore.dump" >/dev/null
gcloud storage cp "$BACKUP_BUCKET/$BACKUP_OBJECT.sha256" "$work_dir/restore.dump.sha256" >/dev/null
expected="$(cut -d ' ' -f 1 "$work_dir/restore.dump.sha256")"
actual="$(sha256sum "$work_dir/restore.dump" | cut -d ' ' -f 1)"
[[ "$expected" == "$actual" ]] || { echo "Backup checksum mismatch" >&2; exit 3; }
if [[ "$(psql --dbname="service=phase24" --tuples-only --no-align --command="SELECT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema'))")" != "f" ]]; then
  echo "Restore target is not empty; use a newly provisioned isolated database" >&2
  exit 3
fi
pg_restore --exit-on-error --no-owner --no-acl --dbname="service=phase24" "$work_dir/restore.dump"
echo "Restore completed to the explicitly selected fresh staging database. Run the documented smoke and row-count checks next."
