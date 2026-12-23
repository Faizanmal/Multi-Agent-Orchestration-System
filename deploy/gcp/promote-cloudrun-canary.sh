#!/usr/bin/env bash
# Promote the currently tagged, health-checked release candidate after observation.
set -euo pipefail
: "${CLOUD_RUN_SERVICE:?Set CLOUD_RUN_SERVICE to the service under review}"
REGION="${GCP_REGION:-us-central1}"
SERVICE_JSON="$(gcloud run services describe "$CLOUD_RUN_SERVICE" --region="$REGION" --format=json)"
REVISION="$(python -c 'import json,sys; d=json.load(sys.stdin); print(next(t["revisionName"] for t in d["status"]["traffic"] if t.get("tag")=="release-candidate"))' <<< "$SERVICE_JSON")"
CANARY_URL="$(python -c 'import json,sys; d=json.load(sys.stdin); print(next(t["url"] for t in d["status"]["traffic"] if t.get("tag")=="release-candidate"))' <<< "$SERVICE_JSON")"
curl --fail --silent --show-error --max-time 30 "$CANARY_URL/health/ready/" >/dev/null
echo "Candidate $REVISION passed readiness. Require the observation window and product/security owner approval before continuing."
read -r -p "Type PROMOTE $REVISION to move 100% traffic: " confirmation
[[ "$confirmation" == "PROMOTE $REVISION" ]] || { echo "Promotion cancelled"; exit 2; }
gcloud run services update-traffic "$CLOUD_RUN_SERVICE" --region="$REGION" --to-revisions="${REVISION}=100"
echo "Promoted $REVISION. Retain the prior revision for immediate rollback."
