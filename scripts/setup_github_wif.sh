#!/usr/bin/env bash
# One-time Google Cloud WIF setup. Run locally while signed in as the Google Cloud project owner.
# This creates no Drive access by itself; share only the HSK1 source folder with the printed SA.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-}"
REPO="lethienhieuhcm-web/Chinese-Language"
POOL="github-actions"
PROVIDER="chinese-language"
SA_NAME="hsk1-drive-reader"

if [[ -z "$PROJECT_ID" ]]; then
  echo "Set PROJECT_ID to the Google Cloud project ID, then rerun." >&2
  exit 2
fi
command -v gcloud >/dev/null || { echo "Install and sign in to gcloud first." >&2; exit 2; }
gcloud config set project "$PROJECT_ID" >/dev/null
gcloud services enable iamcredentials.googleapis.com sts.googleapis.com drive.googleapis.com --project "$PROJECT_ID"

if ! gcloud iam workload-identity-pools describe "$POOL" --project "$PROJECT_ID" --location global >/dev/null 2>&1; then
  gcloud iam workload-identity-pools create "$POOL" --project "$PROJECT_ID" --location global --display-name="GitHub Actions (Chinese Language)"
fi
if ! gcloud iam workload-identity-pools providers describe "$PROVIDER" --project "$PROJECT_ID" --location global --workload-identity-pool "$POOL" >/dev/null 2>&1; then
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER" \
    --project "$PROJECT_ID" --location global --workload-identity-pool "$POOL" \
    --display-name="Chinese-Language main branch" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository=='${REPO}' && assertion.ref=='refs/heads/main'"
else
  gcloud iam workload-identity-pools providers update-oidc "$PROVIDER" \
    --project "$PROJECT_ID" --location global --workload-identity-pool "$POOL" \
    --display-name="Chinese-Language main branch" \
    --issuer-uri="https://token.actions.githubusercontent.com" \
    --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
    --attribute-condition="assertion.repository=='${REPO}' && assertion.ref=='refs/heads/main'"
fi
if ! gcloud iam service-accounts describe "${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com" --project "$PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam service-accounts create "$SA_NAME" --project "$PROJECT_ID" --display-name="Read HSK1 PDFs for GitHub Actions"
fi
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
POOL_RESOURCE="projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL}"
gcloud iam service-accounts add-iam-policy-binding "${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com" \
  --project "$PROJECT_ID" --role roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/${POOL_RESOURCE}/attribute.repository/${REPO}" >/dev/null

printf '\nSet these GitHub Actions repository variables in Settings → Secrets and variables → Actions → Variables:\n'
printf 'WIF_PROVIDER=projects/%s/locations/global/workloadIdentityPools/%s/providers/%s\n' "$PROJECT_NUMBER" "$POOL" "$PROVIDER"
printf 'WIF_SERVICE_ACCOUNT=%s@%s.iam.gserviceaccount.com\n' "$SA_NAME" "$PROJECT_ID"
printf '\nThen share only the HSK1 source folder with this service account as Viewer:\n%s@%s.iam.gserviceaccount.com\n' "$SA_NAME" "$PROJECT_ID"
printf 'Do not share the output folder; the workflow returns only age-encrypted text as a short-lived Actions artifact.\n'
