#!/usr/bin/env bash
# 部署到 GCP Cloud Run（用 Cloud Build 打包，本機不需要 Docker）。
# 用法：bash scripts/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

PROJECT="${GOOGLE_CLOUD_PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-asia-east1}"

gcloud run deploy calculus-map \
  --source . \
  --project "$PROJECT" \
  --region "$REGION" \
  --service-account "calculus-app@$PROJECT.iam.gserviceaccount.com" \
  --build-service-account "projects/$PROJECT/serviceAccounts/calculus-build@$PROJECT.iam.gserviceaccount.com" \
  --allow-unauthenticated \
  --session-affinity \
  --max-instances 2 \
  --memory 1Gi \
  --timeout 3600 \
  --quiet
