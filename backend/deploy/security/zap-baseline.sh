#!/usr/bin/env sh
# OWASP ZAP baseline DAST (passive scan) against the running Docker stack.
# Usage (from backend/): sh deploy/security/zap-baseline.sh
# Reports are written to docs/evidence/dast_zap_baseline.{html,json,md}.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/../../.." && pwd)
REPORTS="$ROOT/docs/evidence"
NETWORK="${ZAP_NETWORK:-backend_default}"
TARGET="${ZAP_TARGET:-http://nginx}"
mkdir -p "$REPORTS"

echo "ZAP baseline -> $TARGET (network $NETWORK)"
set +e
docker run --rm --network "$NETWORK" \
    -v "$REPORTS:/zap/wrk/:rw" \
    zaproxy/zap-stable zap-baseline.py \
    -t "$TARGET" -m 2 \
    -r dast_zap_baseline.html \
    -J dast_zap_baseline.json \
    -w dast_zap_baseline.md
code=$?
set -e

# ZAP baseline exit codes: 0 = pass, 2 = warnings (informational), 1 = fail.
if [ "$code" -eq 1 ]; then
    echo "ZAP reported FAIL findings; see docs/evidence/dast_zap_baseline.html" >&2
    exit 1
fi
echo "ZAP exit code: $code (0=pass, 2=warnings). Reports: $REPORTS"
