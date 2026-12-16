<#
.SYNOPSIS
    Generates cryptographically strong random passwords in .env for all Lalafo PostgreSQL roles.
#>
[CmdletBinding()]
param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$EnvPath = Join-Path $ProjectRoot ".env"

if ((Test-Path $EnvPath) -and -not $Force) {
    Write-Host ".env already exists at $EnvPath. Use -Force to overwrite." -ForegroundColor Yellow
    exit 0
}

function New-StrongSecret {
    param([int]$Length = 32)
    # URL-safe and SQL-safe alphabet to avoid DSN encoding issues while keeping ~190 bits of entropy
    $chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789_-"
    $bytes = New-Object byte[] $Length
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
    } finally {
        $rng.Dispose()
    }
    $result = -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
    return $result
}

$adminPass = New-StrongSecret 32
$migratorPass = New-StrongSecret 32
$appPass = New-StrongSecret 32
$mlPass = New-StrongSecret 32
$pgAdminPass = New-StrongSecret 24

$content = @"
# Auto-generated strong secrets (do not commit to Git)
POSTGRES_USER=lalafo_admin
POSTGRES_PASSWORD=$adminPass
POSTGRES_DB=lalafo
POSTGRES_PORT=5433

LALAFO_MIGRATOR_PASSWORD=$migratorPass
LALAFO_APP_PASSWORD=$appPass
LALAFO_ML_READER_PASSWORD=$mlPass

# Backend / AI bot runtime DSN (least-privilege role + mandatory TLS)
DATABASE_URL=postgresql+psycopg://lalafo_app:$appPass@127.0.0.1:5433/lalafo?sslmode=require

# ML training DSN (strict read-only role + mandatory TLS)
ML_DATABASE_URL=postgresql+psycopg://lalafo_ml_reader:$mlPass@127.0.0.1:5433/lalafo?sslmode=require

DB_SSL_MODE=require

# pgAdmin 4 web UI (enabled only with: docker compose --profile admin up -d)
PGADMIN_DEFAULT_EMAIL=admin@example.com
PGADMIN_DEFAULT_PASSWORD=$pgAdminPass
PGADMIN_PORT=5050
"@

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($EnvPath, $content, $utf8NoBom)

# Restrict .env file permissions on Windows to the current user only
try {
    icacls $EnvPath /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
} catch {
    Write-Warning "Could not tighten NTFS ACLs on .env: $_"
}

Write-Host "Generated strong secrets in $EnvPath (restricted to current user)." -ForegroundColor Green
