# COGNEXA one-shot setup (Windows PowerShell). Run from the project root:  .\scripts\setup.ps1
$ErrorActionPreference = "Stop"
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "Created .env from .env.example" }
$content = Get-Content ".env" -Raw
if ($content -match "(?m)^JWT_SECRET_KEY=\s*$") {
  $bytes = New-Object byte[] 48
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $secret = [Convert]::ToBase64String($bytes).Replace("+","-").Replace("/","_").TrimEnd("=")
  $content = $content -replace "(?m)^JWT_SECRET_KEY=\s*$", "JWT_SECRET_KEY=$secret"
  Set-Content ".env" $content -NoNewline
  Write-Host "Generated JWT_SECRET_KEY"
}
Write-Host "`nNext: add OPENAI_API_KEY / QDRANT_* in .env (see docs/GO_LIVE.md), then run:  docker compose up --build"
