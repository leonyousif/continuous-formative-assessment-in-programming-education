$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'runtime_env.ps1')
foreach ($required in @($Task2Php, $Task2PhpIni, (Join-Path $env:TASK2_MOODLE_ROOT 'config.php'))) {
    if (!(Test-Path -LiteralPath $required -PathType Leaf)) { throw "Incomplete native runtime. Missing $required" }
}
$Task2Data = Join-Path $Task2Root 'runtime\pgdata'
$Task2PgLog = Join-Path $Task2Root 'runtime\postgres.log'
$env:PGPASSWORD = $Task2Credentials.database
if (-not (Test-Path -LiteralPath (Join-Path $Task2Data 'PG_VERSION'))) {
    $Task2PwFile = Join-Path $Task2Root 'runtime\pg-password.txt'
    [System.IO.File]::WriteAllText($Task2PwFile, $Task2Credentials.database)
    & (Join-Path $Task2PgBin 'initdb.exe') -D $Task2Data -U moodle_task2 --encoding=UTF8 --locale=C --auth-host=scram-sha-256 --auth-local=scram-sha-256 --pwfile=$Task2PwFile
    if ($LASTEXITCODE -ne 0) { throw 'Isolated PostgreSQL initialization failed.' }
    Remove-Item -LiteralPath $Task2PwFile
}
& (Join-Path $Task2PgBin 'pg_ctl.exe') -D $Task2Data status *> $null
if ($LASTEXITCODE -ne 0) {
    $Task2PgStart = Start-Process -FilePath (Join-Path $Task2PgBin 'pg_ctl.exe') -WindowStyle Hidden -ArgumentList @(
        '-D', ('"' + $Task2Data + '"'), '-l', ('"' + $Task2PgLog + '"'), '-o', '"-p 55432 -h 127.0.0.1"', '-w', 'start'
    ) -PassThru
    # Start-Process -Wait waits for descendants too, including the persistent server.
    if (-not $Task2PgStart.WaitForExit(30000)) { throw 'PostgreSQL control command timed out.' }
    if ($Task2PgStart.ExitCode -ne 0) { throw 'Isolated PostgreSQL could not start. Inspect runtime/postgres.log.' }
}
$Task2DbExists = & (Join-Path $Task2PgBin 'psql.exe') -h 127.0.0.1 -p 55432 -U moodle_task2 -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='moodle_task2'"
if ($LASTEXITCODE -ne 0) { throw 'Cannot connect to isolated PostgreSQL.' }
if (-not $Task2DbExists) {
    & (Join-Path $Task2PgBin 'createdb.exe') -h 127.0.0.1 -p 55432 -U moodle_task2 -E UTF8 -T template0 moodle_task2
    if ($LASTEXITCODE -ne 0) { throw 'Creating the isolated Moodle database failed.' }
}
if (-not (Test-Path -LiteralPath (Join-Path $Task2Root 'runtime\installed'))) {
    $run = New-TaskRunDirectory 'install'
    & $Task2Php -c $Task2PhpIni (Join-Path $PSScriptRoot 'install.php') *> (Join-Path $run 'moodle-install.log')
    if ($LASTEXITCODE -ne 0) { throw "Moodle installation failed. Inspect $run/moodle-install.log." }
    New-Item -ItemType File -Path (Join-Path $Task2Root 'runtime\installed') | Out-Null
}
$Task2PhpRunning = $false
$Task2PidFile = Join-Path $Task2Root 'runtime\php-server.pid'
if (Test-Path -LiteralPath $Task2PidFile) {
    $Task2ServerPid = [int](Get-Content -LiteralPath $Task2PidFile)
    $Task2ExistingServer = Get-Process -Id $Task2ServerPid -ErrorAction SilentlyContinue
    $Task2PhpRunning = $Task2ExistingServer -and $Task2ExistingServer.Path -eq $Task2Php
}
if (-not $Task2PhpRunning) {
    $Task2Server = Start-Process -FilePath $Task2Php -WindowStyle Hidden -ArgumentList @(
        '-c', ('"' + $Task2PhpIni + '"'), '-S', '127.0.0.1:8080', '-t', ('"' + (Join-Path $env:TASK2_MOODLE_ROOT 'public') + '"')
    ) -RedirectStandardOutput (Join-Path $Task2Root 'runtime\php-server.out.log') -RedirectStandardError (Join-Path $Task2Root 'runtime\php-server.err.log') -PassThru
    $Task2Server.Id | Set-Content -LiteralPath $Task2PidFile
}
Remove-Item Env:\PGPASSWORD
Write-Output 'Task2 services started: Moodle on localhost:8080; isolated PostgreSQL on 127.0.0.1:55432.'
