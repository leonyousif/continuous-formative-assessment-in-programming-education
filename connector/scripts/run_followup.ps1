param([switch]$RestoreProbe)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root 'runtime'
$runId = [guid]::NewGuid().ToString('N')
$logs = Join-Path $runtime "followup-$runId"
$task2 = Join-Path (Split-Path -Parent $root) 'experiments/moodle-comments'
$php = Join-Path $task2 'runtime/php/php.exe'
$ini = Join-Path $task2 'runtime/php/php.ini'
. (Join-Path $PSScriptRoot '..\..\scripts\native-env.ps1')
$output = Join-Path (New-TaskRunDirectory followup) "followup-$runId.json"
$pg = Join-Path (Get-TaskPostgresBin) 'pg_ctl.exe'
foreach ($required in @($php, $ini, (Join-Path $runtime 'moodle/config.php'), (Join-Path $runtime 'pgdata/PG_VERSION'))) {
    if (!(Test-Path -LiteralPath $required -PathType Leaf)) { throw "Incomplete native runtime. Missing $required" }
}
$data = Join-Path $runtime 'pgdata'
$public = Join-Path $runtime 'moodle/public'
$databaseStarted = $false
$server = $null
$report = [ordered]@{
    run_id = $runId
    command = 'powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run_followup.ps1'
    started_at_utc = [DateTime]::UtcNow.ToString('o')
    environment = [ordered]@{ url = 'http://localhost:8081'; database_port = 55433 }
    checks = [ordered]@{}
    failures = @()
}

Push-Location $root
try {
    New-Item -ItemType Directory -Path $logs | Out-Null
    & $pg -D $data status *> $null
    if ($LASTEXITCODE -ne 3) { throw 'Expected the copied PostgreSQL cluster to be stopped.' }
    foreach ($port in @(8081, 8082, 8083, 55433)) {
        $probe = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $port)
        try { $probe.Start() } finally { $probe.Stop() }
    }
    $database = Start-Process $pg -WindowStyle Hidden -PassThru -ArgumentList @(
        '-D', ('"' + $data + '"'), '-l', ('"' + (Join-Path $logs 'postgres.log') + '"'), '-o', '"-p 55433 -h 127.0.0.1"', '-w', 'start')
    if (!$database.WaitForExit(30000) -or $database.ExitCode -ne 0) { throw 'Copied PostgreSQL failed to start.' }
    $databaseStarted = $true
    $env:TASK2_DB_HOST = '127.0.0.1'
    $env:TASK2_DB_PORT = '55433'
    $env:TASK2_DATAROOT = Join-Path $runtime 'moodledata'
    $env:TASK2_DB_PASSWORD = (Get-Content -Raw -LiteralPath (Join-Path $runtime 'credentials.json') | ConvertFrom-Json).database
    $server = Start-Process $php -WindowStyle Hidden -PassThru -ArgumentList @(
        '-c', ('"' + $ini + '"'), '-S', '127.0.0.1:8081', '-t', ('"' + $public + '"')) -RedirectStandardOutput (Join-Path $logs 'php.out.log') `
        -RedirectStandardError (Join-Path $logs 'php.err.log')
    Start-Sleep -Milliseconds 400
    if ($server.HasExited) { throw 'Copied PHP server failed to start.' }
    $report.environment.php = (& $php -c $ini -r 'echo PHP_VERSION;')
    $report.environment.postgresql = (& $pg --version)
    $report.environment.python = (& python --version)

    $suites = @('test_student', 'test_student_states', 'test_verification', 'test_stale', 'test_live')
    if ($RestoreProbe) {
        $report.command += ' -RestoreProbe'
        $suites = @('restore_probe')
    }
    foreach ($suite in $suites) {
        $started = [DateTime]::UtcNow.ToString('o')
        if ($suite -eq 'test_stale') {
            $command = 'powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test_stale.ps1'
            & powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test_stale.ps1 | Tee-Object -FilePath (Join-Path $logs "$suite.log")
        } elseif ($suite -eq 'restore_probe') {
            $command = 'python -B scripts/test_student_states.py --restore-probe'
            & python -B scripts/test_student_states.py --restore-probe | Tee-Object -FilePath (Join-Path $logs "$suite.log")
        } else {
            $command = "python -B scripts/$suite.py"
            & python -B "scripts/$suite.py" | Tee-Object -FilePath (Join-Path $logs "$suite.log")
        }
        $exitCode = $LASTEXITCODE
        $report.checks[$suite] = [ordered]@{ command = $command; started_at_utc = $started; exit_code = $exitCode }
        if ($exitCode -eq 0 -and $suite -eq 'test_live') {
            $report.checks[$suite].result = Get-Content -Raw -LiteralPath (Join-Path $logs "$suite.log") | ConvertFrom-Json
        }
        if ($exitCode -eq 0 -and $suite -eq 'test_stale') {
            $report.checks[$suite].result = (Get-Content -Raw -LiteralPath (Join-Path $logs "$suite.log")).Trim()
        }
        if ($exitCode -ne 0) { $report.failures += "$suite exited with code $exitCode" }
    }
} catch {
    $report.failures += $_.Exception.Message
} finally {
    try {
        if ($server -and !$server.HasExited) { $server.Kill(); $server.WaitForExit() }
        $report.php_stopped = !$server -or $server.HasExited
    } catch { $report.failures += 'Could not stop the launched PHP worker.' }
    if ($databaseStarted) {
        & $pg -D $data -m fast -w stop
        $report.postgresql_stopped = $LASTEXITCODE -eq 0
        if (!$report.postgresql_stopped) { $report.failures += 'Could not stop the copied PostgreSQL cluster.' }
    }
    $report.finished_at_utc = [DateTime]::UtcNow.ToString('o')
    $report | ConvertTo-Json -Depth 8 | Set-Content -Encoding utf8 -LiteralPath $output
    Write-Output "Follow-up run summary $output"
    Pop-Location
}
if ($report.failures.Count) { exit 1 }
