# Nexus hazirligi salt okunur. Ham kimlik basılmaz. Yükseltilmemiş oturum.
param(
    [Parameter(Mandatory = $true)][string]$InstallRoot,
    [Parameter(Mandatory = $true)][ValidateSet("basliklar", "kuru", "yukle", "geri-al")][string]$Islem,
    [string]$Kaynak = "",
    [string]$Esleme = "",
    [string]$Parti = "",
    [string]$YazmaKoku = ""
)
$ErrorActionPreference = "Stop"
$utf8 = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = $utf8
$OutputEncoding = $utf8
if ($env:OS -eq "Windows_NT") {
    $izin = $YazmaKoku
    if (-not $izin) { $izin = $env:MDORM_YAZMA_KOK }
    if (-not $izin) { $izin = $env:USERPROFILE }
    if (-not $izin) { throw "Yazma koku yok." }
    $izinTam = [System.IO.Path]::GetFullPath($izin).TrimEnd('\')
    $tam = [System.IO.Path]::GetFullPath($InstallRoot)
    if (-not ($tam.Equals($izinTam, [System.StringComparison]::OrdinalIgnoreCase) -or $tam.StartsWith($izinTam + '\', [System.StringComparison]::OrdinalIgnoreCase))) {
        throw "Yazma yalniz izinli kok altindadir."
    }
}
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$split = Resolve-MdrmSplitRoot -InstallRoot $InstallRoot
$python = Join-Path ([string]$split.runtime_root) ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Kurulum .venv python.exe yok. Global py kullanılmadı." }
$bilet = Join-Path ([string]$split.runtime_root) "sir\karar.bilet"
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
if ($uygulamaAd -eq "postgres" -or $uygulamaAd -eq "PROD") { throw "Bu veritabani reddedildi. Sır basılmadı." }
if ($sahip) {
    $sahipAd = Get-MdrmVeritabaniAdi $sahip
    if ($sahipAd -eq "postgres" -or $sahipAd -eq "PROD") { throw "Bu veritabani reddedildi. Sır basılmadı." }
}
if ($Islem -ne "basliklar" -and -not (Test-Path -LiteralPath $bilet)) { throw "Karar bileti dosyası yok. Sır yazılmadı." }
if ((-not $Esleme) -and ($Islem -eq "kuru" -or $Islem -eq "yukle" -or $Islem -eq "basliklar")) {
    $Esleme = Join-Path (Get-MdrmPackageRoot) "docs\ornek\nexus-esleme-bicim1.json"
}
$arg = @("-W", "ignore:authlib.jose module is deprecated:DeprecationWarning", "-m", "mdorm", "nexus")
if ($Islem -eq "basliklar") { $arg += @("basliklar", "--kaynak", $Kaynak, "--esleme", $Esleme) }
elseif ($Islem -eq "kuru") { $arg += @("yukle", "--kuru", "--kaynak", $Kaynak, "--esleme", $Esleme, "--kurulum", [string]$split.runtime_root) }
elseif ($Islem -eq "yukle") { $arg += @("yukle", "--kaynak", $Kaynak, "--esleme", $Esleme, "--kurulum", [string]$split.runtime_root) }
else { $arg += @("geri-al", "--parti", $Parti, "--onayla", "--kurulum", [string]$split.runtime_root) }
$cocuk = @{
    MDORM_ENV = $ortam
    MDORM_PORT = $port
    MDORM_HOST = "127.0.0.1"
    PYTHONPATH = (Get-MdrmPackageRoot)
    PYTHONNOUSERSITE = "1"
    PYTHONIOENCODING = "utf-8"
    PYTHONUTF8 = "1"
}
if ($Islem -ne "basliklar") { $cocuk["MDORM_KARAR_BILET_DOSYA"] = $bilet }
if ($ortam -eq "DEV") { $cocuk["MDORM_ALLOW_SYNTHETIC_OIDC"] = "1" }
$sonuc = Invoke-MdrmNative -FilePath $python -ArgumentList $arg -ChildEnvironment $cocuk -WorkingDirectory ([string]$split.runtime_root)
if ($sonuc.Text) {
    $aktarilan = @($sonuc.Text -split "`r?`n" | Where-Object { $_ -notmatch "^kısmi yazıldı; geri almak için: geri-al --parti " })
    if ($aktarilan.Count -gt 0) { Write-Output ($aktarilan -join "`n") }
}
if ($sonuc.ExitCode -eq 3) {
    $partiSatir = ""
    $yazilanSatir = "0"
    if ($sonuc.Text) {
        foreach ($satir in @($sonuc.Text -split "`r?`n")) {
            if ($satir -match "^parti\t(.+)$") { $partiSatir = $Matches[1].Trim() }
            elseif ($satir -match "^yazilan\t(.+)$") { $yazilanSatir = $Matches[1].Trim() }
        }
    }
    if ($partiSatir -and $yazilanSatir -ne "0") {
        Write-Output ("kısmi yazıldı; geri almak için: geri-al --parti " + $partiSatir)
    }
    exit 3
}
if ($sonuc.ExitCode -ne 0) { throw "Nexus komutu kapandı. Sır basılmadı." }
if ($Islem -eq "yukle" -or $Islem -eq "geri-al") { Write-Output "yazildi" }
