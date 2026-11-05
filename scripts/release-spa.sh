#!/usr/bin/env bash
# Build the Cognito-mode SPA, check the bundle for local credentials/UI, upload it to the SPA
# bucket (B01) and invalidate the entry document. Operator-run with the deploy role, or by scripts/deploy.sh
# (apply --spa, or the spa command) from the Deploy workflow.
#
#   VITE_COGNITO_DOMAIN=https://<prefix>.auth.ap-southeast-1.amazoncognito.com \
#   VITE_COGNITO_USER_POOL_ID=ap-southeast-1_<pool id> \
#   VITE_COGNITO_CLIENT_ID=<spa client id> scripts/release-spa.sh <spa bucket> <cloudfront distribution id>
#
# No CloudFront custom error responses are needed or allowed: the spa_routing function already
# rewrites extensionless paths such as /auth/callback, and a distribution-wide 403/404 rewrite
# would replace the API's own JSON errors (edge.tofu).
set -euo pipefail
cd "$(dirname "$0")/.."

bucket="${1:?usage: $0 <spa bucket> <distribution id>}"; distribution="${2:?usage: $0 <spa bucket> <distribution id>}"
: "${VITE_COGNITO_DOMAIN:?set VITE_COGNITO_DOMAIN}" "${VITE_COGNITO_CLIENT_ID:?set VITE_COGNITO_CLIENT_ID}"
[[ "$VITE_COGNITO_DOMAIN" =~ ^https://[a-z0-9-]+\.auth\.ap-southeast-1\.amazoncognito\.com$ ]] || { echo "Unexpected Cognito domain." >&2; exit 2; }
if [ "${VITE_COGNITO_SIGN_IN_UI:-custom}" != hosted ]; then
  : "${VITE_COGNITO_USER_POOL_ID:?set VITE_COGNITO_USER_POOL_ID for custom sign-in}"
  [[ "$VITE_COGNITO_USER_POOL_ID" =~ ^ap-southeast-1_[A-Za-z0-9]+$ ]] || { echo "Unexpected Cognito pool region." >&2; exit 2; }
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then echo "Refusing: tracked changes are not committed." >&2; exit 1; fi

cd frontend
npm ci
VITE_AUTH_MODE=cognito npm run build
npm run test:cognito-bundle

# Hashed assets are immutable; index.html must always be revalidated.
aws s3 sync dist/ "s3://$bucket/" --delete --exclude index.html --cache-control "public, max-age=31536000, immutable"
aws s3 cp dist/index.html "s3://$bucket/index.html" --cache-control "no-cache" --content-type "text/html; charset=utf-8"
aws cloudfront create-invalidation --distribution-id "$distribution" --paths /index.html / >/dev/null
echo "Released SPA from $(git rev-parse --short HEAD) to s3://$bucket and invalidated /index.html."
