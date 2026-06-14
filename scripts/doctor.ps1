param(
    [string]$Python = "C:\Users\cxb17\AppData\Local\Python\pythoncore-3.14-64\python.exe",
    [switch]$SkipPytestCollect
)

$ErrorActionPreference = "Continue"
$ProjectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")

function Write-Section {
    param([string]$Name)
    Write-Host ""
    Write-Host "== $Name =="
}

function Test-CommandExists {
    param([string]$Name)
    return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Get-FileState {
    param([string]$Path)
    $item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if ($item) {
        [PSCustomObject]@{
            path = $item.FullName
            exists = $true
            length = $item.Length
            last_write_time = $item.LastWriteTime
        }
    } else {
        [PSCustomObject]@{
            path = $Path
            exists = $false
            length = $null
            last_write_time = $null
        }
    }
}

Write-Host "Ozon platform read-only environment doctor"
Write-Host "project_root=$ProjectRoot"
Write-Host "policy=no env values, no service startup, no Chrome launch, no Ozon writes"

Write-Section "Python"
if (Test-Path -LiteralPath $Python) {
    & $Python --version
} else {
    Write-Host "python_missing=$Python"
}

Write-Section "Dependency manifests"
$manifestNames = @(
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
    "uv.lock",
    "poetry.lock",
    "Pipfile",
    "Pipfile.lock",
    "environment.yml",
    "setup.py",
    "setup.cfg"
)
foreach ($name in $manifestNames) {
    $state = Get-FileState -Path (Join-Path $ProjectRoot $name)
    "{0} exists={1} length={2}" -f $name, $state.exists, $state.length
}

Write-Section "Git"
git -C $ProjectRoot rev-parse --show-toplevel 2>$null
if ($LASTEXITCODE -ne 0) {
    "git_repo=false exit=$LASTEXITCODE"
} else {
    git -C $ProjectRoot status --short
}

Write-Section "Docker"
"docker_cli={0}" -f (Test-CommandExists "docker")
if (Test-Path -LiteralPath (Join-Path $ProjectRoot "Dockerfile")) {
    Select-String -LiteralPath (Join-Path $ProjectRoot "Dockerfile") -Pattern "requirements|COPY|pip install" |
        ForEach-Object { "Dockerfile:{0}: {1}" -f $_.LineNumber, $_.Line.Trim() }
}

Write-Section "CI"
$ciPaths = @(
    ".github",
    ".gitlab-ci.yml",
    "Jenkinsfile",
    "azure-pipelines.yml"
)
foreach ($path in $ciPaths) {
    $state = Get-FileState -Path (Join-Path $ProjectRoot $path)
    "{0} exists={1}" -f $path, $state.exists
}

Write-Section "Environment files metadata only"
$envState = Get-FileState -Path (Join-Path $ProjectRoot ".env")
".env exists={0} length={1} last_write_time={2}" -f $envState.exists, $envState.length, $envState.last_write_time
$envExampleState = Get-FileState -Path (Join-Path $ProjectRoot ".env.example")
".env.example exists={0} length={1}" -f $envExampleState.exists, $envExampleState.length

Write-Section "Runtime artifacts"
$profileDirs = Get-ChildItem -LiteralPath $ProjectRoot -Recurse -Force -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match "chrome|profile|cdp" }
"profile_like_dir_count={0}" -f $profileDirs.Count
$profileDirs | Select-Object -First 12 -ExpandProperty FullName

$dbFiles = Get-ChildItem -LiteralPath $ProjectRoot -Recurse -Force -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match "\.(db|sqlite|sqlite3)$" }
"db_file_count={0}" -f $dbFiles.Count
$dbFiles |
    Where-Object { $_.FullName -match "ozon\.db$|collected_products\.db$|products\.db$|ozon_platform\.db$|competitor_history\.db$" } |
    Select-Object FullName, Length, LastWriteTime |
    Format-Table -AutoSize

$tempEntries = Get-ChildItem -LiteralPath $ProjectRoot -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match "^(\.pytest_tmp|\.tmp|pytest-|tmp|temp)" }
"project_temp_like_entry_count={0}" -f $tempEntries.Count
$tempEntries | Select-Object -First 12 Mode, Name, LastWriteTime | Format-Table -AutoSize

Write-Section "Pytest collect"
if ($SkipPytestCollect) {
    "pytest_collect=skipped"
} elseif (Test-Path -LiteralPath $Python) {
    Push-Location $ProjectRoot
    try {
        & $Python -m pytest --collect-only -q
        "pytest_collect_exit=$LASTEXITCODE"
    } finally {
        Pop-Location
    }
} else {
    "pytest_collect=skipped_python_missing"
}
