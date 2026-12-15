$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (!(Test-Path .venv\Scripts\python.exe)) {
    py -3.12 -m venv .venv
    & .venv\Scripts\python -m pip install -r requirements.txt
    if ($LASTEXITCODE) { throw 'Dependency installation failed' }
}
if (!(Test-Path web\node_modules)) {
    npm.cmd ci --prefix web
    if ($LASTEXITCODE) { throw 'npm ci failed' }
}
if ((Test-Path .cache\pg\PG_VERSION) -or !(Test-Path .env)) { & .\scripts\postgres.ps1 }
npm.cmd run build --prefix web
if ($LASTEXITCODE) { throw 'Frontend build failed' }
$worker = Start-Process -FilePath "$PWD\.venv\Scripts\python.exe" -ArgumentList '-m','backend.worker' -WindowStyle Hidden -PassThru
try {
    & .venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8791
} finally {
    if (!$worker.HasExited) { Stop-Process -Id $worker.Id }
}
