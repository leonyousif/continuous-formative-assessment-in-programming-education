# Only import literal development paths. Never evaluate .env as PowerShell.
$repoEnv = Join-Path (Split-Path -Parent $PSScriptRoot) '.env'
if (Test-Path -LiteralPath $repoEnv) {
    foreach ($line in Get-Content -LiteralPath $repoEnv) {
        if ($line -match '^\s*(MOODLE_SOURCE|POSTGRES_BIN|TASK2_MAJORDOMO|TASK2_JAVA|TASK3_CALCULATOR|ZITA_SOURCE)\s*=\s*(.+)$') {
            $key = $Matches[1]
            $value = $Matches[2].Trim().Trim('"', "'")
            if ($value -and $null -eq [Environment]::GetEnvironmentVariable($key)) {
                [Environment]::SetEnvironmentVariable($key, $value, 'Process')
            }
        }
    }
}

function Get-TaskPostgresBin {
    if ($env:POSTGRES_BIN) {
        $bin = $env:POSTGRES_BIN
    } else {
        $bin = (Get-Command pg_ctl.exe -ErrorAction Stop).Source | Split-Path -Parent
    }
    foreach ($exe in 'pg_ctl.exe', 'initdb.exe', 'psql.exe', 'createdb.exe') {
        if (!(Test-Path -LiteralPath (Join-Path $bin $exe) -PathType Leaf)) {
            throw "Missing $exe. Set POSTGRES_BIN to the PostgreSQL 18 bin directory."
        }
    }
    return $bin
}

function Get-TaskMoodleSource {
    param([string]$Destination)
    if (!$env:MOODLE_SOURCE) { throw 'Set MOODLE_SOURCE to a clean Moodle source directory.' }
    $source = (Resolve-Path -LiteralPath $env:MOODLE_SOURCE -ErrorAction Stop).Path.TrimEnd('\')
    $dest = [IO.Path]::GetFullPath($Destination).TrimEnd('\')
    if (($source + '\').StartsWith($dest + '\', [StringComparison]::OrdinalIgnoreCase) -or
        ($dest + '\').StartsWith($source + '\', [StringComparison]::OrdinalIgnoreCase) -or
        (Test-Path -LiteralPath (Join-Path $source 'config.php')) -or
        !(Test-Path -LiteralPath (Join-Path $source 'public\version.php') -PathType Leaf)) {
        throw 'Expected an unconfigured Moodle source tree separate from the runtime.'
    }
    return $source
}

function New-TaskRunDirectory {
    param([ValidateSet('prepare', 'install', 'followup')][string]$Purpose)
    $folder = Join-Path (Split-Path -Parent $PSScriptRoot) ("runs/$Purpose-" + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $folder -ErrorAction Stop | Out-Null
    Write-Host "Run directory: $folder"
    return $folder
}
