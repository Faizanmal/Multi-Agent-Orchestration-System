# Safe local health smoke for this project.
# Usage: .\scripts\smoke-health.ps1 [-BaseUrl http://127.0.0.1:8001]

param(
  [string]$BaseUrl = "http://127.0.0.1:8001"
)

$ErrorActionPreference = "Stop"
$paths = @("/health/", "/health/live/", "/health/ready/")

foreach ($p in $paths) {
  $url = "$BaseUrl$p"
  $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 15
  Write-Host "$($r.StatusCode) $url"
  Write-Host $r.Content
  if ($r.StatusCode -ne 200) { exit 1 }
}

# Guard: detect wrong service on the port
$health = (Invoke-WebRequest -Uri "$BaseUrl/health/" -UseBasicParsing).Content
if ($health -match "nexus-titan-api") {
  Write-Error "Port serves nexus-titan-api, not Multi-Agent Orchestration System"
  exit 2
}
if ($health -notmatch '"status"\s*:\s*"healthy"') {
  Write-Error "Unexpected health payload: $health"
  exit 3
}

Write-Host "SMOKE_OK"
