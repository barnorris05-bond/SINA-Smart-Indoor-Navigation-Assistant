# prepare-runtime.ps1
#
# Builds the portable Python runtime that the desktop app ships under
# resources\python. Idempotent: if the runtime already imports its
# dependencies it exits immediately.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\prepare-runtime.ps1
#
# The runtime is a python.org embeddable distribution with Lib\site-packages
# enabled in its ._pth file, plus the engine's core dependencies. It is
# gitignored; run this before `npm run dist`.

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$rt = Join-Path $root ".runtime\python"
$py = Join-Path $rt "python.exe"

if (Test-Path $py) {
  & $py -c "import numpy, cv2" 2>$null | Out-Null
  if ($LASTEXITCODE -eq 0) {
    Write-Host "Bundled Python runtime ready: $py"
    exit 0
  }
}

Write-Host "Preparing bundled Python runtime in $rt ..."
New-Item -ItemType Directory -Force -Path $rt | Out-Null

$zip = Join-Path $env:TEMP "sina-python-embed.zip"
if (-not (Test-Path $zip)) {
  Invoke-WebRequest -UseBasicParsing `
    -Uri "https://www.python.org/ftp/python/3.13.9/python-3.13.9-embed-amd64.zip" `
    -OutFile $zip
}
Expand-Archive -Path $zip -DestinationPath $rt -Force

# Enable site-packages (embeddable distributions are isolated by default).
$pth = (Get-ChildItem $rt -Filter "python*._pth" | Select-Object -First 1).FullName
$lines = Get-Content $pth
$lines = $lines -replace '^\s*#\s*import site\s*$', 'import site'
if ($lines -notcontains 'Lib\site-packages') { $lines += 'Lib\site-packages' }
Set-Content -Path $pth -Value $lines -Encoding ASCII

$pkgs = Join-Path $rt "Lib\site-packages"
New-Item -ItemType Directory -Force -Path $pkgs | Out-Null

$venvPy = Join-Path $root ".venv\Scripts\python.exe"
if (Test-Path $venvPy) {
  & $venvPy -m pip install --disable-pip-version-check --only-binary=:all: `
      --target $pkgs numpy opencv-python pyttsx3
} else {
  & py -3 -m pip install --disable-pip-version-check --only-binary=:all: `
      --target $pkgs numpy opencv-python pyttsx3
}
if ($LASTEXITCODE -ne 0) { throw "pip install into the bundled runtime failed" }

& $py -c "import numpy, cv2; print('bundled numpy', numpy.__version__, 'cv2', cv2.__version__)"
if ($LASTEXITCODE -ne 0) { throw "bundled runtime import check failed" }
Write-Host "Bundled Python runtime ready: $py"
