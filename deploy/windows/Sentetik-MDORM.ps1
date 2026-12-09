# Sentetik yuk. Sır oturuma yazılmaz. Cagiran ortam geri gelir.
param(
    [Parameter(Mandatory = $true)][string]$InstallRoot,
    [Parameter(Mandatory = $true)][ValidateSet("kuru", "yukle", "temizle", "onayla")][string]$Islem
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$split = Resolve-MdrmSplitRoot -InstallRoot $InstallRoot
$python = Join-Path ([string]$split.runtime_root) ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Kurulum .venv python.exe yok. Global py kullanılmadı." }
$bilet = Join-Path ([string]$split.runtime_root) "sir\karar.bilet"
if ($Islem -ne "kuru" -and -not (Test-Path -LiteralPath $bilet)) { throw "Karar bileti dosyası yok. Sır yazılmadı." }
$uygulama = ""
$sahip = ""
$ortam = "DEV"
$port = ""
Get-Content -LiteralPath ([string]$split.secret_file) -Encoding UTF8 | ForEach-Object {
    if ($_ -match "^MDORM_DATABASE_URL=(.*)$") { $uygulama = $Matches[1] }
    elseif ($_ -match "^MDORM_DATABASE_URL_OWNER=(.*)$") { $sahip = $Matches[1] }
    elseif ($_ -match "^MDORM_ENV=(.*)$") { $ortam = $Matches[1].Trim() }
    elseif ($_ -match "^MDORM_PORT=(.*)$") { $port = $Matches[1].Trim() }
}
if (-not $uygulama) { throw "Uygulama baglantisi yok. Sır basılmadı." }
if ($ortam -eq "PROD") { throw "PROD reddedildi. Sır basılmadı." }
if (-not $port) {
    $manifest = [string]$split.manifest
    if (Test-Path -LiteralPath $manifest) {
        $govde = (Read-MdrmUtf8Text -Path $manifest) | ConvertFrom-Json
        if ($null -ne $govde.port) { $port = [string][int]$govde.port }
    }
}
if (-not $port) { throw "Manifest portu yok. 8741 varsayilmadi." }
function Get-MdrmVeritabaniAdi([string]$url) {
    if (-not $url) { return "" }
    $govde = $url.Split("?")[0]
    if ($govde -match '^(?<s>[A-Za-z][A-Za-z0-9+.-]*):') {
        if ($Matches.s -eq "http") { throw "Duz HTTP reddedildi. Sır basılmadı." }
    }
    $kes = $govde.LastIndexOf("/")
    if ($kes -lt 0) { return "" }
    return $govde.Substring($kes + 1)
}
$uygulamaAd = Get-MdrmVeritabaniAdi $uygulama
if (-not $uygulamaAd) { throw "Uygulama baglantisinda veritabani adi yok. Sır basılmadı." }
if ($uygulamaAd -eq "postgres" -or $uygulamaAd -eq "PROD") { throw "Bu veritabani reddedildi. Sır basılmadı." }
if ($sahip) {
    $sahipAd = Get-MdrmVeritabaniAdi $sahip
    if ($sahipAd -eq "postgres" -or $sahipAd -eq "PROD") { throw "Bu veritabani reddedildi. Sır basılmadı." }
    if ($sahipAd -ne $uygulamaAd) { throw "Sahip bağlantısının veritabanı uygulama ile aynı değil. Sır basılmadı." }
}
if (($Islem -eq "temizle" -or $Islem -eq "onayla") -and -not $sahip) { throw "Sahip baglantisi yok. Sır basılmadı." }
$arg = @("-W", "ignore:authlib.jose module is deprecated:DeprecationWarning", "-m", "mdorm", "sentetik")
if ($Islem -eq "kuru") { $arg += @("yukle", "--kuru", "--kurulum", [string]$split.runtime_root) }
elseif ($Islem -eq "yukle") { $arg += @("yukle", "--kurulum", [string]$split.runtime_root) }
elseif ($Islem -eq "temizle") { $arg += @("temizle", "--kurulum", [string]$split.runtime_root) }
else { $arg += @("temizle", "--onayla", "--kurulum", [string]$split.runtime_root) }
$cocuk = @{
    MDORM_ENV = $ortam
    MDORM_PORT = $port
    MDORM_HOST = "127.0.0.1"
    MDORM_KARAR_BILET_DOSYA = $bilet
    PYTHONPATH = (Get-MdrmPackageRoot)
    PYTHONNOUSERSITE = "1"
}
if ($ortam -eq "DEV") { $cocuk["MDORM_ALLOW_SYNTHETIC_OIDC"] = "1" }
$sonuc = Invoke-MdrmNative -FilePath $python -ArgumentList $arg -ChildEnvironment $cocuk -WorkingDirectory ([string]$split.runtime_root)
if ($sonuc.ExitCode -ne 0) { throw "Sentetik komut kapandı. Sır basılmadı." }
Write-Output "yazildi"
