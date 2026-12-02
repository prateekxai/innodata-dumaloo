#!/usr/bin/env bash
# Deploy the showcase (RUNBOOK.md step 6). Prints every command before running it; needs the
# platform CLIs (gcloud or render, wrangler) logged in by the human. Nothing here holds a secret.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
run() { echo "+ $*"; "$@"; }
TARGET="${DEPLOY_TARGET:-cloudrun}"
if [ "$TARGET" = "cloudrun" ]; then
  : "${GCP_PROJECT:?set GCP_PROJECT}"; REGION="${GCP_REGION:-asia-south1}"
  run gcloud builds submit --project "$GCP_PROJECT" --tag "gcr.io/$GCP_PROJECT/mdrs-api" --file Dockerfile.api .
  run gcloud run services replace deploy/cloudrun.yaml --project "$GCP_PROJECT" --region "$REGION"
else
  echo "Render: connect the repository and use deploy/render.yaml (render.com -> New -> Blueprint)."
fi
run bash -c "cd web && npm ci && NEXT_PUBLIC_API_BASE=${NEXT_PUBLIC_API_BASE:-} npm run build"
run npx --yes wrangler@3 pages deploy web/out --project-name "${PAGES_PROJECT:-mdrs-datahall}"
