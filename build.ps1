param([ValidatePattern('^[0-9A-Fa-f]{40}$')][string]$CertificateThumbprint, [string]$TimestampServer, [switch]$MsiOnly)
$ErrorActionPreference='Stop'
function Set-StudioSignature([string]$Path) {
    if (!$CertificateThumbprint) { Write-Warning "Unsigned build: $Path"; return }
    if (!$TimestampServer) { throw 'Provide the certificate authority timestamp server' }
    $cert=Get-Item -LiteralPath "Cert:\CurrentUser\My\$CertificateThumbprint"
    $result=Set-AuthenticodeSignature -FilePath $Path -Certificate $cert -HashAlgorithm SHA256 -TimestampServer $TimestampServer
    if ($result.Status -ne 'Valid' -or !$result.TimeStamperCertificate) { throw "Signing or timestamp failed: $Path" }
}
Set-Location $PSScriptRoot
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    $python=Join-Path (Split-Path -Parent $PSScriptRoot) '.venv\Scripts\python.exe'
}
if (!(Test-Path -LiteralPath $python)) { throw 'Create a Python environment as described in README.md' }
$env:PYINSTALLER_CONFIG_DIR="$PSScriptRoot\build\config"
$dist=Join-Path $PSScriptRoot 'dist\Studio320'
New-Item -ItemType Directory -Force -Path build | Out-Null
& $python package_assets.py
if ($LASTEXITCODE) { throw 'Icon build failed' }
& $python -m PyInstaller --exclude-module sympy --icon build\Shiguang.ico --windowed --onedir --distpath $dist --name Shiguang --noconfirm --log-level WARN desktop.py
if ($LASTEXITCODE) { throw 'PyInstaller failed' }
& $python package_assets.py "$dist\Shiguang"
if ($LASTEXITCODE) { throw 'Runtime packaging failed' }
Set-StudioSignature "$dist\Shiguang\Shiguang.exe"
& $python -c "import os,subprocess,sys; subprocess.run([sys.argv[1], '--self-test'], env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), check=True, timeout=30)" "$dist\Shiguang\Shiguang.exe"
if ($LASTEXITCODE) { throw 'Packaged application startup test failed' }
$oldTemp=$env:TEMP
$oldTmp=$env:TMP
try {
    $env:TEMP=(New-Item -ItemType Directory -Force -Path build\msi-temp).FullName
    $env:TMP=$env:TEMP
    & $python make_msi.py
    if ($LASTEXITCODE) { throw 'MSI build failed' }
} finally {
    $env:TEMP=$oldTemp
    $env:TMP=$oldTmp
}
$msi='dist\Shiguang-Studio-3.2.0.msi'
Set-StudioSignature $msi
(Get-FileHash $msi).Hash | Set-Content -Encoding ascii "$msi.sha256"
Get-Item $msi
if ($MsiOnly) { return }


& $python portable.py
if ($LASTEXITCODE) { throw 'Portable package verification failed' }

