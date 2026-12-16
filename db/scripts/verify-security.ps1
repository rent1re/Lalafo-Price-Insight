<#
.SYNOPSIS
    Runs security verification checks against the running Lalafo PostgreSQL container.
#>
$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$EnvPath = Join-Path $ProjectRoot ".env"

if (-not (Test-Path $EnvPath)) {
    throw ".env not found. Run .\scripts\init-secrets.ps1 first."
}

$envMap = @{}
Get-Content $EnvPath | ForEach-Object {
    if ($_ -match '^\s*([A-Z0-9_]+)=(.*)$') {
        $envMap[$matches[1]] = $matches[2]
    }
}

$adminUser = $envMap["POSTGRES_USER"]
$adminPass = $envMap["POSTGRES_PASSWORD"]
$appPass = $envMap["LALAFO_APP_PASSWORD"]
$mlPass = $envMap["LALAFO_ML_READER_PASSWORD"]
$dbName = $envMap["POSTGRES_DB"]

function Invoke-Psql {
    param(
        [string]$User,
        [string]$Password,
        [string]$SslMode,
        [string]$Sql
    )
    $dsn = "postgresql://${User}:${Password}@127.0.0.1:5432/${dbName}?sslmode=${SslMode}"
    $previousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $out = docker compose -f (Join-Path $ProjectRoot "docker-compose.yml") exec -T db psql "$dsn" -tAc "$Sql" 2>&1
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorActionPreference
    }
    return @{ ExitCode = $exitCode; Output = ($out -join "`n") }
}

$failures = 0

Write-Host "1. Checking non-TLS rejection (sslmode=disable must fail)..."
$res = Invoke-Psql -User $adminUser -Password $adminPass -SslMode "disable" -Sql "SELECT 1;"
if ($res.ExitCode -ne 0) {
    Write-Host "   PASS: Plaintext TCP rejected." -ForegroundColor Green
} else {
    Write-Host "   FAIL: Plaintext TCP was allowed!" -ForegroundColor Red
    $failures++
}

Write-Host "2. Checking TLS connection & pg_stat_ssl..."
$res = Invoke-Psql -User $adminUser -Password $adminPass -SslMode "require" -Sql "SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid();"
if ($res.ExitCode -eq 0 -and $res.Output.Trim() -eq "t") {
    Write-Host "   PASS: TLS active on PostgreSQL connection." -ForegroundColor Green
} else {
    Write-Host "   FAIL: TLS check failed ($($res.Output))." -ForegroundColor Red
    $failures++
}

Write-Host "3. Checking SCRAM-SHA-256 encryption..."
$res = Invoke-Psql -User $adminUser -Password $adminPass -SslMode "require" -Sql "SHOW password_encryption;"
if ($res.ExitCode -eq 0 -and $res.Output.Trim() -eq "scram-sha-256") {
    Write-Host "   PASS: password_encryption = scram-sha-256." -ForegroundColor Green
} else {
    Write-Host "   FAIL: password_encryption = $($res.Output)." -ForegroundColor Red
    $failures++
}

Write-Host "4. Checking PUBLIC cannot CREATE in schema public..."
$res = Invoke-Psql -User $adminUser -Password $adminPass -SslMode "require" -Sql "SELECT has_schema_privilege('public', 'public', 'CREATE');"
if ($res.ExitCode -eq 0 -and $res.Output.Trim() -eq "f") {
    Write-Host "   PASS: PUBLIC has no CREATE privilege." -ForegroundColor Green
} else {
    Write-Host "   FAIL: PUBLIC still has CREATE privilege!" -ForegroundColor Red
    $failures++
}

Write-Host "5. Checking lalafo_app cannot DROP or DELETE audit logs..."
$res = Invoke-Psql -User "lalafo_app" -Password $appPass -SslMode "require" -Sql "DELETE FROM price_predictions;"
if ($res.ExitCode -ne 0) {
    Write-Host "   PASS: lalafo_app cannot DELETE from price_predictions." -ForegroundColor Green
} else {
    Write-Host "   FAIL: lalafo_app was able to DELETE audit rows!" -ForegroundColor Red
    $failures++
}

Write-Host "6. Checking lalafo_ml_reader is strictly read-only..."
$res = Invoke-Psql -User "lalafo_ml_reader" -Password $mlPass -SslMode "require" -Sql "INSERT INTO sources (code, name) VALUES ('hack', 'hack');"
if ($res.ExitCode -ne 0) {
    Write-Host "   PASS: lalafo_ml_reader blocked from INSERT." -ForegroundColor Green
} else {
    Write-Host "   FAIL: lalafo_ml_reader was able to INSERT!" -ForegroundColor Red
    $failures++
}

if ($failures -gt 0) {
    Write-Host "`nSecurity verification FAILED with $failures issue(s)." -ForegroundColor Red
    exit 1
}

Write-Host "`nAll security checks PASSED." -ForegroundColor Green
