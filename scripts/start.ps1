param([string]$Python = "python", [int]$Port = 8787)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)
if (!(Test-Path ".venv/Scripts/python.exe")) {
    & $Python -m venv .venv
    if ($LASTEXITCODE) { throw "Python 3.12+ is required." }
}
& .venv/Scripts/python.exe -m pip install -r requirements.lock --disable-pip-version-check
if ($LASTEXITCODE) { throw "Dependency installation failed." }
if (!(Test-Path "web/node_modules/next")) {
    npm.cmd ci --prefix web --no-fund
    if ($LASTEXITCODE) { throw "Frontend installation failed." }
}
if (!(Test-Path "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe") -and !$env:BROWSER_EXECUTABLE) {
    $env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $PWD ".runtime/browsers"
    & .venv/Scripts/python.exe -m playwright install chromium
    if ($LASTEXITCODE) { throw "Browser setup failed." }
}
& .venv/Scripts/python.exe scripts/dev.py --port $Port

