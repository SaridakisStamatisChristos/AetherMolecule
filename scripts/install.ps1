param([string]$Bundle = '', [string]$EnvDir = '.venv')
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if ($Bundle -and !(Test-Path (Join-Path $Bundle 'requirements.lock') -PathType Leaf)) { throw 'Offline bundle requires requirements.lock and wheelhouse/' }
python -m venv $EnvDir
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$py = Join-Path $EnvDir 'Scripts/python.exe'
if ($Bundle) {
    & $py -m pip install --no-index --find-links (Join-Path $Bundle 'wheelhouse') --require-hashes -r (Join-Path $Bundle 'requirements.lock')
} else { & $py -m pip install . }
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $py -m pip check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& (Join-Path $EnvDir 'Scripts/aethermolecule.exe') doctor
exit $LASTEXITCODE
