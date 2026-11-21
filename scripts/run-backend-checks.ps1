# Normalized backend checks for local/CI-like runs.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\backend")

$env:DJANGO_SETTINGS_MODULE = if ($env:DJANGO_SETTINGS_MODULE) { $env:DJANGO_SETTINGS_MODULE } else { "backend.settings" }
if (-not $env:SECRET_KEY) {
  $env:SECRET_KEY = "dev-only-insecure-secret-key-change-me-before-launch-50chars"
}
if (-not $env:DEBUG) { $env:DEBUG = "True" }

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

& $py manage.py check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $py manage.py makemigrations --check --dry-run
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "BACKEND_CHECKS_OK"
