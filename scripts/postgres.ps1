$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$bin = "$PWD\web\node_modules\@embedded-postgres\windows-x64\native\bin"
if (!(Test-Path "$bin\pg_ctl.exe")) { throw "Run npm ci --prefix web first or use Compose" }
New-Item .cache -ItemType Directory -Force | Out-Null
if (!(Test-Path .cache\pg\PG_VERSION)) {
    if (Test-Path .env) { throw "Existing .env found. Use its own database or configure a separate checkout." }
    $pw = [guid]::NewGuid().ToString("N")
    Set-Content .cache\pgpw -Value $pw -Encoding ascii
    & "$bin\initdb.exe" -D .cache\pg --encoding=UTF8 --locale=C -U postgres --auth=scram-sha-256 --pwfile=.cache\pgpw
    if ($LASTEXITCODE) { throw "initdb failed" }
    Set-Content .env "DATABASE_URL=postgresql://postgres:$pw@127.0.0.1:55439/postgres" -Encoding ascii
    Add-Content .env "DEMO_MODE=true" -Encoding ascii
}
& "$bin\pg_ctl.exe" -D .cache\pg status
if ($LASTEXITCODE) {
    & "$bin\pg_ctl.exe" -D .cache\pg -l .cache\pg.log -o "-h 127.0.0.1 -p 55439" -w start
    if ($LASTEXITCODE) { throw "PostgreSQL did not start. Check .cache\pg.log" }
}
