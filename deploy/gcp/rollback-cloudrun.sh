#!/usr/bin/env bash
# Move API traffic to a named prior healthy revision; requires explicit operator confirmation.
set -euo pipefail
: "${CLOUD_RUN_SERVICE:?Set CLOUD_RUN_SERVICE}"
: "${ROLLBACK_REVISION:?Set ROLLBACK_REVISION to the reviewed healthy revision ID}"
REGION="${GCP_REGION:-us-central1}"
gcloud run revisions describe "$ROLLBACK_REVISION" --service="$CLOUD_RUN_SERVICE" --region="$REGION" --format='value(status.conditions[0].status)' | grep -qx True
read -r -p "Type ROLLBACK $CLOUD_RUN_SERVICE to $ROLLBACK_REVISION: " confirmation
[[ "$confirmation" == "ROLLBACK $CLOUD_RUN_SERVICE to $ROLLBACK_REVISION" ]] || { echo "Rollback cancelled"; exit 2; }
gcloud run services update-traffic "$CLOUD_RUN_SERVICE" --region="$REGION" --to-revisions="${ROLLBACK_REVISION}=100"
echo "Traffic moved to $ROLLBACK_REVISION. Revert additive database changes separately only after data compatibility review."
