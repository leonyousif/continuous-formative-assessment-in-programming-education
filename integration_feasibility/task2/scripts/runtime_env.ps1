# Dot-source this file to configure only the calling process for task2.
$Task2Root = Split-Path -Parent $PSScriptRoot
$Task2Credentials = Get-Content -LiteralPath (Join-Path $Task2Root 'runtime\credentials.json') -Raw | ConvertFrom-Json
$env:TASK2_DB_PASSWORD = $Task2Credentials.database
$env:TASK2_ADMIN_PASSWORD = $Task2Credentials.admin
$env:TASK2_USER_PASSWORD = $Task2Credentials.users
$env:TASK2_DB_HOST = '127.0.0.1'
$env:TASK2_DB_PORT = '55432'
$env:TASK2_MOODLE_ROOT = Join-Path $Task2Root 'runtime\moodle'
$env:TASK2_DATAROOT = Join-Path $Task2Root 'runtime\moodledata'
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-17'
$env:PATH = (Join-Path $env:JAVA_HOME 'bin') + ';' + $env:PATH
$Task2Php = Join-Path $Task2Root 'runtime\php\php.exe'
$Task2PhpIni = Join-Path $Task2Root 'runtime\php\php.ini'
$Task2PgBin = 'C:\Program Files\PostgreSQL\18\bin'
