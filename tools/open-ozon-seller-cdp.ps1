param(
    [int]$Port = 9333,
    [string]$ProfileDir = "D:\ozon\Projects\browser_data_ozon",
    [string]$Url = "https://seller.ozon.ru/app/analytics/what-to-sell/all-queries"
)

$ErrorActionPreference = "Stop"

$chromeCandidates = @(
    "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
    "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
)

$browserPath = $chromeCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $browserPath) {
    throw "Chrome or Edge executable was not found."
}

New-Item -ItemType Directory -Force -Path $ProfileDir | Out-Null

Start-Process -FilePath $browserPath -ArgumentList @(
    "--remote-debugging-port=$Port",
    "--user-data-dir=$ProfileDir",
    "--no-first-run",
    "--no-default-browser-check",
    $Url
) -WindowStyle Normal

Start-Sleep -Seconds 5

$version = Invoke-RestMethod -Uri "http://localhost:$Port/json/version" -Method Get
[pscustomobject]@{
    port = $Port
    profile_dir = $ProfileDir
    browser = $version.Browser
    url = $Url
    next_command = "py tools\export_ozon_seller_market_evidence.py --cdp-url http://localhost:$Port --output data\operator_acceptance\ozon-seller-market-evidence-$Port.json"
} | ConvertTo-Json -Depth 4
