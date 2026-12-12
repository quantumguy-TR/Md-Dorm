# MDORM Windows kurulumu. Varsayılan sahne kullanıcı profilindeki MDORM-STAGE klasörüdür.
# -WorkspaceRoot verilirse kurulum yalnız o kökün MDORM-DEV çocuğuna yazılır.
# Güvenlik duvarı, PATH, hizmet ve mevcut python süreci değişmez.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidateSet("DEV")][string]$Env,
    [Parameter(Mandatory = $true)][int]$Port,
    [string]$WorkspaceRoot,
    [string]$InstallRoot,
    [switch]$PreflightOnly,
    [switch]$Apply
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$explicit = $PSBoundParameters.ContainsKey("WorkspaceRoot")
if (-not $explicit) {
    if (-not $env:USERPROFILE) { throw "USERPROFILE yok. Varsayılan sahne kurulamaz." }
    $WorkspaceRoot = Join-Path $env:USERPROFILE "MDORM-STAGE"
}
if (-not $InstallRoot) { $InstallRoot = Join-Path $WorkspaceRoot "MDORM-DEV" }
if ((Test-Path -LiteralPath (Join-Path $InstallRoot "pgdata")) -or (Test-Path -LiteralPath (Join-Path $InstallRoot "pgsql"))) {
    throw "Bu kök PostgreSQL proje kökü. Runtime metadata'sı oraya yazılmaz."
}
Invoke-MdrmPolicy -WorkspaceRoot $WorkspaceRoot -InstallRoot $InstallRoot -Port $Port -Explicit:$explicit
Write-Output "Ön kontrol uygun. Ortam=$Env Kok=$InstallRoot"
Write-Output "Ön kontrol dosyası yazılmadı. Süreç argümanı toplanmadı."
if (-not $Apply -or $PreflightOnly) {
    Write-Output "Dosya kopyalanmadı. Hizmet, güvenlik duvarı ve PATH değişmedi."
    return
}
Invoke-MdrmPolicy -WorkspaceRoot $WorkspaceRoot -InstallRoot $InstallRoot -Port $Port -Explicit:$explicit
$packageRoot = Get-MdrmPackageRoot
New-Item -ItemType Directory -Path $InstallRoot | Out-Null
Get-ChildItem -LiteralPath $packageRoot -Force | Where-Object { $_.Name -ne ".venv" -and $_.Name -ne "secrets" } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $InstallRoot $_.Name) -Recurse -Force
}
$pyPath = Resolve-MdrmNativePath -FilePath "py"
$versionRun = Invoke-MdrmNative -FilePath $pyPath -ArgumentList @("-3.12","-c","import sys; print(sys.version.split()[0])")
$version = $versionRun.Text.Trim()
if (-not $version.StartsWith("3.12.")) { throw "Python 3.12 gerekli. Bulunan: $version" }
$venvDir = Join-Path $InstallRoot ".venv"
$mdrmNative = Invoke-MdrmNative -FilePath $pyPath -ArgumentList @("-3.12","-m","venv",$venvDir)
$venvPython = Join-Path $venvDir "Scripts\python.exe"
$prefixRun = Invoke-MdrmNative -FilePath $venvPython -ArgumentList @("-c","import sys; print(sys.prefix)")
$prefix = $prefixRun.Text.Trim()
if (-not $prefix.StartsWith([IO.Path]::GetFullPath($InstallRoot).TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw "Sanal ortam proje kökünün dışında. Kurulum durduruldu."
}
$mdrmNative = Invoke-MdrmNative -FilePath $venvPython -ArgumentList @("-m","pip","install","--require-virtualenv","--disable-pip-version-check","-r",(Join-Path $InstallRoot "requirements.lock")) -TimeoutSec 7200
function Assert-MdrmWheel {
    param([string]$Python, [string]$Spec, [string]$PinPath, [string]$Filter)
    if (-not (Test-Path -LiteralPath $PinPath)) { throw "$PinPath yok. Kurulum durduruldu." }
    $wheelDir = Join-Path $InstallRoot "run\wheelcheck"
    New-Item -ItemType Directory -Force -Path $wheelDir | Out-Null
    try {
        $mdrmNative = Invoke-MdrmNative -FilePath $Python -ArgumentList @("-m","pip","download",$Spec,"--no-deps","--disable-pip-version-check","-d",$wheelDir)
        if ($mdrmNative.ExitCode -ne 0) { throw "$Spec tekerleği alınamadı. Kurulum durduruldu." }
        $pinLine = (Get-Content -LiteralPath $PinPath -TotalCount 1).Trim()
        $pinParts = @($pinLine -split '\s+')
        if ($pinParts.Count -lt 2) { throw "$PinPath satırı eksik. Kurulum durduruldu." }
        $expected = $pinParts[0].ToLowerInvariant()
        $wheel = Get-ChildItem -LiteralPath $wheelDir -Filter $Filter | Select-Object -First 1
        if ($null -eq $wheel) { throw "$Spec tekerleği yok. Kurulum durduruldu." }
        $actual = (Get-FileHash -LiteralPath $wheel.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($actual -ne $expected) { throw "$Spec özeti pin dosyasıyla uyuşmuyor. Kurulum durduruldu." }
    } finally {
        if (Test-Path -LiteralPath $wheelDir) { Remove-Item -LiteralPath $wheelDir -Recurse -Force }
    }
}
Assert-MdrmWheel $venvPython "pypdf==6.1.1" (Join-Path $InstallRoot "deploy\pypdf.sha256") "pypdf-6.1.1-*.whl"
Assert-MdrmWheel $venvPython "pika==1.4.4" (Join-Path $InstallRoot "deploy\pika.sha256") "pika-1.4.4-*.whl"
$manifest = @{
    urun = "mdorm"
    surum = "0.1.154.dev0"
    ortam = "DEV"
    workspace = $WorkspaceRoot
    kok = $InstallRoot
    port = $Port
    hizmet = $null
    otomatik_baslangic = $false
} | ConvertTo-Json
$utf8 = New-Object System.Text.UTF8Encoding $false
[void][IO.File]::WriteAllText((Join-Path $InstallRoot "install-manifest.json"), $manifest, $utf8)
Write-Output "DEV kökü açıldı. Servis başlatılmadı. PostgreSQL bu betikte kurulmaz. Güvenlik duvarı ve PATH değişmedi."
