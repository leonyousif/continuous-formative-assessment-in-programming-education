$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'runtime_env.ps1')
$Task2PidFile = Join-Path $Task2Root 'runtime\php-server.pid'
if (Test-Path -LiteralPath $Task2PidFile) {
    $Task2ServerPid = [int](Get-Content -LiteralPath $Task2PidFile)
    $Task2Server = Get-Process -Id $Task2ServerPid -ErrorAction SilentlyContinue
    if ($Task2Server -and $Task2Server.Path -eq $Task2Php) {
        Stop-Process -Id $Task2ServerPid
    }
}
$Task2Data = Join-Path $Task2Root 'runtime\pgdata'
if (Test-Path -LiteralPath (Join-Path $Task2Data 'PG_VERSION')) {
    & (Join-Path $Task2PgBin 'pg_ctl.exe') -D $Task2Data -m fast -w stop
}
Write-Output 'Stopped only task2 PHP and its separate PostgreSQL cluster; test data retained.'
