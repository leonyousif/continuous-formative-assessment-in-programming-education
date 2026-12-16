$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root 'runtime'
$env:REVISION_MOODLE_ROOT = Join-Path $runtime 'moodle'
$env:TASK2_DATAROOT = Join-Path $runtime 'moodledata'
$env:TASK2_DB_HOST = '127.0.0.1'
$env:TASK2_DB_PORT = '55433'
$env:TASK2_DB_PASSWORD = (Get-Content (Join-Path $runtime 'credentials.json') -Raw | ConvertFrom-Json).database
$task2 = Join-Path (Split-Path $root -Parent) 'experiments/moodle-comments'
$binding = (Get-Content (Join-Path $task2 'runtime\manifest.json') -Raw | ConvertFrom-Json).bindings.a1_main.identity
$php = Join-Path $task2 'runtime\php\php.exe'
$ini = Join-Path $task2 'runtime\php\php.ini'
$changer = Join-Path $PSScriptRoot 'change_timestamp.php'
try {
    & $php -c $ini $changer $binding.submission_id ($binding.modified_at + 1)
    if ($LASTEXITCODE -ne 0) { throw 'Could not change synthetic revision.' }
    & python -B (Join-Path $PSScriptRoot 'verify_stale.py')
    if ($LASTEXITCODE -ne 0) { throw 'Stale readback check failed.' }
} finally {
    & $php -c $ini $changer $binding.submission_id $binding.modified_at
    if ($LASTEXITCODE -ne 0) { throw 'WARNING: failed to restore synthetic timestamp.' }
}
