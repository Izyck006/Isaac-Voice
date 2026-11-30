$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (-not (Test-Path '.venv-build\Scripts\python.exe')) {
    & '.venv\Scripts\python.exe' -m venv .venv-build
    if ($LASTEXITCODE -ne 0) { throw 'Could not create packaging environment' }
}
& '.venv-build\Scripts\python.exe' -m pip install '.[voice,documents]' Send2Trash -r requirements-build.txt
if ($LASTEXITCODE -ne 0) { throw 'Packaging dependency install failed' }
& '.venv-build\Scripts\python.exe' -m PyInstaller --noconfirm Isaac.spec
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed' }
Write-Output 'Built dist\Isaac\Isaac.exe. Clean-user-account validation is still required.'
