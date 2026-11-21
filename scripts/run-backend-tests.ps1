# Offline backend pytest (ci_settings). No live provider keys required.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\backend")

$env:DJANGO_SETTINGS_MODULE = "backend.ci_settings"
$env:SECRET_KEY = "ci-test-secret-key-must-be-at-least-50-characters-long-12345"
$env:DEBUG = "False"
$env:GROQ_API_KEY = ""
$env:OPENAI_API_KEY = ""
$env:STRIPE_SECRET_KEY = ""
$env:STRIPE_WEBHOOK_SECRET = ""

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

& $py -m pytest @args
exit $LASTEXITCODE
