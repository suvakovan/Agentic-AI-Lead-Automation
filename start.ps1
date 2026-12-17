param(
    [string]$Database = "demo.db",
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    [switch]$Seed,
    [switch]$OpenBrowser,
    [switch]$Check,
    [switch]$WithN8n
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Error "Virtual environment not found at $Python. Create .venv and install requirements first."
}

$ArgsList = @("start.py", "--database", $Database, "--backend-port", "$BackendPort", "--frontend-port", "$FrontendPort")
if ($Seed) { $ArgsList += "--seed" }
if ($OpenBrowser) { $ArgsList += "--open-browser" }
if ($Check) { $ArgsList += "--check" }
if ($WithN8n) { $ArgsList += "--with-n8n" }

Push-Location $Root
try {
    & $Python @ArgsList
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
