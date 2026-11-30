# OWASP ZAP baseline DAST (passive scan) against the running Docker stack.
# Usage (from backend/): .\deploy\security\zap-baseline.ps1
# Reports are written to docs/evidence/dast_zap_baseline.{html,json,md}.
param(
    [string]$Target = "http://nginx",
    [string]$Network = "backend_default"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $PSScriptRoot))
$reports = Join-Path $root "docs\evidence"
New-Item -ItemType Directory -Force -Path $reports | Out-Null

Write-Host "ZAP baseline -> $Target (network $Network)"
docker run --rm --network $Network `
    -v "${reports}:/zap/wrk/:rw" `
    zaproxy/zap-stable zap-baseline.py `
    -t $Target -m 2 `
    -r dast_zap_baseline.html `
    -J dast_zap_baseline.json `
    -w dast_zap_baseline.md

# ZAP baseline exit codes: 0 = pass, 2 = warnings (informational), 1 = fail.
$code = $LASTEXITCODE
if ($code -eq 1) {
    throw "ZAP reported FAIL findings; see docs/evidence/dast_zap_baseline.html"
}
Write-Host "ZAP exit code: $code (0=pass, 2=warnings). Reports: $reports"
