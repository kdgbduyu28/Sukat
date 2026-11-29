#!/usr/bin/env bash
# Build the dashboard against the live API and upload it to Cloudflare Pages.
#   SUKAT_API_URL=https://sukat-api-muad.onrender.com ./scripts/deploy-web.sh
set -euo pipefail
cd "$(dirname "$0")/../frontend"
: "${SUKAT_API_URL:?Set SUKAT_API_URL to the Render API address}"
VITE_API_URL="$SUKAT_API_URL" npm run build
npx wrangler pages deploy dist --project-name sukat-insights --branch main
