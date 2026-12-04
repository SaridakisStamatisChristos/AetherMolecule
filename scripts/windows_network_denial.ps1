# Disposable CI runner only; program-specific outbound firewall rules, removed in finally.
param([string]$Output = "evidence/network-denied.json")
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true') { throw 'Run this harness only on a disposable GitHub Actions runner.' }
$python = (Get-Command python).Source
$basePython = (& $python -c "import sys; print(sys._base_executable)").Trim()
$browserPath = (& $python -c "from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()").Trim()
$browserRoot = Split-Path (Split-Path (Split-Path $browserPath))
$programs = @($python, $basePython)
$programs += @(Get-ChildItem -Path $browserRoot -Recurse -File -Filter '*.exe' | Where-Object { $_.Name -in @('chrome.exe','chrome-headless-shell.exe','headless_shell.exe') } | Select-Object -ExpandProperty FullName)
$programs = @($programs | Sort-Object -Unique)
if ($programs.Count -lt 2) { throw 'Browser executable inventory missing' }
$env:AMOL_DENIAL_TARGET = (& $python -c "import socket; print(socket.gethostbyname('github.com'))").Trim()
& $python -c "import os,socket; socket.create_connection((os.environ['AMOL_DENIAL_TARGET'],443),timeout=10).close()"
if ($LASTEXITCODE -ne 0) { throw 'External baseline connection unavailable' }
$group = 'AetherMolecule-CI-' + [guid]::NewGuid().ToString()
try {
    foreach ($program in $programs) {
        New-NetFirewallRule -DisplayName "$group-$([guid]::NewGuid())" -Group $group -Direction Outbound -Action Block -Profile Any -Program $program -RemoteAddress Any | Out-Null
    }
    $rules = @(Get-NetFirewallRule -Group $group -PolicyStore ActiveStore)
    if ($rules.Count -ne $programs.Count) { throw 'Firewall rules not active' }
    # Windows Filtering Platform normally permits local loopback. The smoke must prove it, not assume it.
    & $python scripts/network_denied_smoke.py $Output
    if ($LASTEXITCODE -ne 0) { throw 'Isolated Windows smoke failed' }
} finally {
    Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
}
& $python -c "import os,socket; socket.create_connection((os.environ['AMOL_DENIAL_TARGET'],443),timeout=10).close()"
if ($LASTEXITCODE -ne 0) { throw 'External route did not recover after firewall cleanup' }
