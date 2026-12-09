# Ilk BT yoneticisi. Parola yalniz sahip ACL'li profil dosyasina yazilir.
param(
    [Parameter(Mandatory = $true)][string]$InstallRoot,
    [Parameter(Mandatory = $true)][string]$Kullanici,
    [ValidateSet("Ilk", "Kullanici-Ekle")][string]$Islem = "Ilk",
    [string]$Rol = "",
    [string]$Sektor = "",
    [string]$Firma = ""
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$split = Resolve-MdrmSplitRoot -InstallRoot $InstallRoot
$secret = Get-Content -LiteralPath ([string]$split.secret_file) -Encoding UTF8
$uygulamaUrl = ""
foreach ($line in $secret) {
    if ($line -match "^MDORM_DATABASE_URL=(.*)$") { $uygulamaUrl = $Matches[1] }
}
if (-not $uygulamaUrl) { throw "Uygulama baglantisi yok." }
$manifestPath = [string]$split.manifest
if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Manifest yok. Hesap yazilmadi. 8741 varsayilmadi." }
$manifest = (Read-MdrmUtf8Text -Path $manifestPath) | ConvertFrom-Json
if ($null -eq $manifest.port -or [string]$manifest.port -eq "") { throw "Manifest portu yok. Hesap yazilmadi. 8741 varsayilmadi." }
$cocukOrtam = @{
    MDORM_DATABASE_URL = $uygulamaUrl
    MDORM_ENV = "DEV"
    MDORM_HOST = "127.0.0.1"
    MDORM_PORT = [string][int]$manifest.port
    MDORM_ALLOW_SYNTHETIC_OIDC = "0"
    MDORM_AUTH_LOCAL = "1"
    MDORM_AUTH_LOCAL_LOOPBACK = "1"
    MDORM_BIND_NON_LOOPBACK = "0"
    PYTHONPATH = (Get-MdrmPackageRoot)
    PYTHONNOUSERSITE = "1"
}
$python = Join-Path ([string]$split.runtime_root) ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Kurulum .venv python.exe yok. Global py kullanılmadı." }
$uyari = @("-W","ignore:authlib.jose module is deprecated:DeprecationWarning")
if ($Islem -eq "Kullanici-Ekle") {
    if (-not $Rol -or -not $Sektor -or -not $Firma) { throw "Kullanici-Ekle rol, sektor ve firma ister." }
    $dosya = Join-Path $env:USERPROFILE ("MDORM-STAGE\secrets\kullanici-" + $Kullanici + ".txt")
    $mdrmNative = Invoke-MdrmNative -FilePath $python -ArgumentList ($uyari + @("-m","mdorm.cli","kullanici-ekle","--kullanici",$Kullanici,"--rol",$Rol,"--sektor",$Sektor,"--firma",$Firma,"--dosya",$dosya)) -ChildEnvironment $cocukOrtam
    if ($mdrmNative.ExitCode -ne 0) { throw "Kullanici yazilmadi. Parola basilmadi." }
} else {
    $dosya = Join-Path $env:USERPROFILE "MDORM-STAGE\secrets\ilk-yonetici.txt"
    $ciktiRun = Invoke-MdrmNative -FilePath $python -ArgumentList ($uyari + @("-m","mdorm.cli","ilk-yonetici","--kullanici",$Kullanici,"--dosya",$dosya)) -ChildEnvironment $cocukOrtam
    $cikti = $ciktiRun.Text
    if ($ciktiRun.ExitCode -ne 0 -and $cikti -match "Yonetici zaten var") {
        Write-Output "Yonetici zaten var. Parola dosyasi duruyor. Uzerine yazilmadi. Parola basilmadi."
        if (Test-Path -LiteralPath $dosya) { Protect-MdrmPrivateFile -Path $dosya }
        return
    }
    if ($ciktiRun.ExitCode -ne 0 -and $cikti -match "Veritabani baglantisi yok") {
        throw "Veritabani baglantisi yok. Hesap yazilmadi. Parola basilmadi."
    }
    if ($ciktiRun.ExitCode -ne 0 -and $cikti -match "Parola dosyasi bos") {
        throw "Parola dosyasi bos. Uzerine yazilmadi. Hesap olusmadi. Parola basilmadi."
    }
    if ($ciktiRun.ExitCode -ne 0) { throw "Ilk yonetici yazilmadi. Parola basilmadi." }
}
if (-not (Test-Path -LiteralPath $dosya)) { throw "Parola dosyası yazılmadı. Parola basılmadı." }
Protect-MdrmPrivateFile -Path $dosya
Write-Output "yazildi"
