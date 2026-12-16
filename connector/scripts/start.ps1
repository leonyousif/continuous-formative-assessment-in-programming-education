$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root 'runtime'
$credentials = Get-Content (Join-Path $runtime 'credentials.json') -Raw | ConvertFrom-Json
$env:TASK2_DB_PASSWORD = $credentials.database
$env:TASK2_DB_HOST = '127.0.0.1'
$env:TASK2_DB_PORT = '55433'
$env:TASK2_DATAROOT = Join-Path $runtime 'moodledata'
$env:REVISION_MOODLE_ROOT = Join-Path $runtime 'moodle'
$php = Join-Path (Split-Path $root -Parent) 'experiments\moodle-comments\runtime\php\php.exe'
$ini = Join-Path (Split-Path $root -Parent) 'experiments\moodle-comments\runtime\php\php.ini'
. (Join-Path $PSScriptRoot '..\..\scripts\native-env.ps1')
$pg = Join-Path (Get-TaskPostgresBin) 'pg_ctl.exe'
foreach ($required in @($php, $ini, (Join-Path $runtime 'moodle/config.php'), (Join-Path $runtime 'pgdata/PG_VERSION'))) {
    if (!(Test-Path -LiteralPath $required -PathType Leaf)) { throw "Incomplete native runtime. Missing $required" }
}
$data = Join-Path $runtime 'pgdata'
& $pg -D $data status *> $null
if ($LASTEXITCODE -ne 0) {
    $proc = Start-Process $pg -WindowStyle Hidden -ArgumentList @('-D', ('"' + $data + '"'), '-l', ('"' + (Join-Path $runtime 'postgres.log') + '"'), '-o', '"-p 55433 -h 127.0.0.1"', '-w', 'start') -PassThru
    if (!$proc.WaitForExit(30000) -or $proc.ExitCode -ne 0) { throw 'Isolated PostgreSQL failed to start.' }
}
$destination = Join-Path $env:REVISION_MOODLE_ROOT 'public\local\revisioningest'
if (!(Test-Path $destination)) { New-Item -ItemType Directory -Path $destination | Out-Null }
Copy-Item (Join-Path $root '..\moodle\local\revisioningest\*') $destination -Recurse -Force
& $php -c $ini (Join-Path $env:REVISION_MOODLE_ROOT 'admin\cli\upgrade.php') --non-interactive
if ($LASTEXITCODE -ne 0) { throw 'Moodle plugin upgrade failed.' }
& $php -c $ini (Join-Path $PSScriptRoot 'setup_service.php')
if ($LASTEXITCODE -ne 0) { throw 'Service setup failed.' }
$server = Start-Process $php -WindowStyle Hidden -ArgumentList @('-c', ('"' + $ini + '"'), '-S', '127.0.0.1:8081', '-t', ('"' + (Join-Path $env:REVISION_MOODLE_ROOT 'public') + '"')) -RedirectStandardOutput (Join-Path $runtime 'server.out.log') -RedirectStandardError (Join-Path $runtime 'server.err.log') -PassThru
$server.Id | Set-Content (Join-Path $runtime 'server.pid')
Write-Output 'Isolated Moodle started on localhost:8081.'
