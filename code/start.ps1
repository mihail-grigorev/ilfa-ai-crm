$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker Desktop is required. Install and start it, then run this script again."
}
if (-not (Test-Path -LiteralPath ".env")) {
    Copy-Item -LiteralPath ".env.example" -Destination ".env"
    Write-Host "Created .env from the template. Change its passwords before production use."
}
docker compose up -d --build
$deadline = (Get-Date).AddMinutes(2)
do {
    try {
        $health = Invoke-RestMethod -Uri "http://localhost:18000/health" -TimeoutSec 3
        if ($health.status -eq "ok") {
            Write-Host "CRM is ready: http://localhost:3000"
            Write-Host "API documentation: http://localhost:18000/docs"
            exit 0
        }
    } catch { Start-Sleep -Seconds 3 }
} while ((Get-Date) -lt $deadline)
docker compose ps
throw "The backend did not become ready within two minutes. Run: docker compose logs backend"
