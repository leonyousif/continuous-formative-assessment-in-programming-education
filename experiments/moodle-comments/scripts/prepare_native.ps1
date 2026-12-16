# Prepare the original isolated Windows experiment.
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'runtime_env.ps1')
$source = Get-TaskMoodleSource $env:TASK2_MOODLE_ROOT
$runtimeDir = Join-Path $Task2Root 'runtime'
foreach ($dir in @($runtimeDir, $env:TASK2_MOODLE_ROOT)) {
    if ((Test-Path -LiteralPath $dir) -and ((Get-Item -LiteralPath $dir).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Refusing to copy Moodle into a linked runtime directory.'
    }
}
$run = New-TaskRunDirectory 'prepare'
$Task2DownloadRecord = Join-Path $Task2Root 'evidence\php-download.json'
if (Test-Path -LiteralPath $Task2DownloadRecord) {
    $Task2Package = Get-Content -LiteralPath $Task2DownloadRecord -Raw | ConvertFrom-Json
} else {
    $Task2Releases = Invoke-RestMethod -Uri 'https://downloads.php.net/~windows/releases/releases.json'
    $Task2Release = $Task2Releases.'8.3'
    $Task2Zip = $Task2Release.'nts-vs16-x64'.zip
    if (-not $Task2Zip.path -or -not $Task2Zip.sha256) { throw 'Official PHP package metadata is missing.' }
    $Task2Package = [pscustomobject]@{
        version = $Task2Release.version
        url = 'https://downloads.php.net/~windows/releases/' + $Task2Zip.path
        sha256 = $Task2Zip.sha256
        metadata_url = 'https://downloads.php.net/~windows/releases/releases.json'
        retrieved_utc = [DateTime]::UtcNow.ToString('o')
    }
    $Task2DownloadRecord = Join-Path $run 'php-download.json'
    $Task2Package | ConvertTo-Json | Set-Content -LiteralPath $Task2DownloadRecord -Encoding utf8
}
$Task2Archive = Join-Path $Task2Root 'runtime\php.zip'
if (-not (Test-Path -LiteralPath $Task2Archive)) {
    Invoke-WebRequest -Uri $Task2Package.url -OutFile $Task2Archive
}
if ((Get-FileHash -LiteralPath $Task2Archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $Task2Package.sha256.ToLowerInvariant()) {
    throw 'Downloaded PHP archive did not match the official checksum.'
}
if (-not (Test-Path -LiteralPath $Task2Php)) {
    Expand-Archive -LiteralPath $Task2Archive -DestinationPath (Join-Path $Task2Root 'runtime\php')
}
$Task2PhpDir = (Join-Path $Task2Root 'runtime\php').Replace('\', '/')
$Task2IniLines = @(
    'memory_limit=512M', 'max_input_vars=5000', 'upload_max_filesize=20M', 'post_max_size=24M',
    'max_execution_time=120', 'zend.exception_ignore_args=On', 'date.timezone=Australia/Sydney',
    ('extension_dir="' + $Task2PhpDir + '/ext"'),
    'extension=curl', 'extension=gd', 'extension=intl', 'extension=mbstring',
    'extension=openssl', 'extension=pgsql', 'extension=soap', 'extension=sodium',
    'extension=zip', 'extension=fileinfo', 'extension=exif', 'zend_extension=opcache'
)
$Task2IniLines | Set-Content -LiteralPath $Task2PhpIni -Encoding utf8
$env:PATH = (Join-Path $Task2Root 'runtime\php') + ';' + $env:PATH
& $Task2Php -c $Task2PhpIni -v
if ($LASTEXITCODE -ne 0) { throw 'Portable PHP could not start.' }
& $Task2Php -c $Task2PhpIni -m | Set-Content -LiteralPath (Join-Path $run 'php-modules.txt')

# Copy only. No /MIR, /PURGE, /MOVE or source updates.
$Task2Destination = [System.IO.Path]::GetFullPath($env:TASK2_MOODLE_ROOT)
if (-not $Task2Destination.StartsWith($Task2Root + '\', [System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'Moodle runtime destination escaped the task directory.'
}
& robocopy $source $Task2Destination /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XJ /XD .git .codex .agents | Set-Content -LiteralPath (Join-Path $run 'moodle-copy.log')
if ($LASTEXITCODE -ge 8) { throw 'Copying the local Moodle source failed.' }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'config.php') -Destination (Join-Path $Task2Destination 'config.php')
New-Item -ItemType Directory -Path $env:TASK2_DATAROOT -Force | Out-Null
foreach ($Task2Script in (Get-ChildItem -LiteralPath $PSScriptRoot -Filter '*.php' -File)) {
    & $Task2Php -c $Task2PhpIni -l $Task2Script.FullName
    if ($LASTEXITCODE -ne 0) { throw ('PHP syntax check failed: ' + $Task2Script.Name) }
}
Write-Output 'Portable PHP verified; local Moodle source copied into the isolated runtime.'
