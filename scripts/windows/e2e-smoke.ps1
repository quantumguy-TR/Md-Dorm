# Taze PowerShell penceresi. Baslatici ortamini kullanmaz.
# Yalniz verilen sahneleme koku ve veritabani adi. mdorm_dev ve PROD reddedilir.
# Uygulama ve sahip adreslerinin veritabani adi ayni olmak zorundadir. Duz HTTP acilmaz.
param(
    [Parameter(Mandatory = $true)][string]$StagingRoot,
    [Parameter(Mandatory = $true)][string]$Database,
    [string]$Python = "",
    [ValidateSet("", "kuru", "yukle", "temizle")][string]$Islem = ""
)
$ErrorActionPreference = "Stop"
if ($Database -eq "mdorm_dev" -or $Database -eq "postgres") { throw "Bu veritabani reddedildi." }
if ($env:MDORM_ENV -eq "PROD") { throw "PROD reddedildi." }
$kok = [IO.Path]::GetFullPath($StagingRoot)
$sir = Join-Path $kok "secrets\mdorm-dev.env"
$bilet = Join-Path $kok "sir\karar.bilet"
if (-not (Test-Path -LiteralPath $sir)) { throw "Sahneleme sir dosyasi yok." }
if (-not (Test-Path -LiteralPath $bilet)) { throw "Karar bileti dosyasi yok." }
function Get-MdrmVeritabaniAdi([string]$url) {
    if (-not $url) { return "" }
    $govde = $url.Split("?")[0]
    if ($govde -match '^(?<s>[A-Za-z][A-Za-z0-9+.-]*):') {
        if ($Matches.s -eq "http") { throw "Duz HTTP reddedildi." }
    }
    $kes = $govde.LastIndexOf("/")
    if ($kes -lt 0) { return "" }
    return $govde.Substring($kes + 1)
}
$uygulama = ""
$sahip = ""
$ortam = ""
Get-Content -LiteralPath $sir | ForEach-Object {
    if ($_ -match "^MDORM_DATABASE_URL=(.*)$") { $uygulama = $Matches[1] }
    elseif ($_ -match "^MDORM_DATABASE_URL_OWNER=(.*)$") { $sahip = $Matches[1] }
    elseif ($_ -match "^MDORM_ENV=(.*)$") { $ortam = $Matches[1].Trim() }
}
$veritabani = Get-MdrmVeritabaniAdi $uygulama
if (-not $veritabani) { throw "Sahneleme baglantisinda veritabani adi yok." }
if ($veritabani -ne $Database) { throw "Veritabani adi parametreyle uyusmuyor." }
if ($veritabani -eq "mdorm_dev" -or $veritabani -eq "postgres") { throw "mdorm_dev reddedildi." }
if (-not $sahip) { throw "Sahip baglantisi yok." }
$sahipAd = Get-MdrmVeritabaniAdi $sahip
if ($sahipAd -ne $Database) { throw "Sahip veritabani adi parametreyle uyusmuyor." }
if ($sahipAd -eq "mdorm_dev" -or $sahipAd -eq "postgres") { throw "mdorm_dev reddedildi." }
if ($ortam -eq "PROD") { throw "PROD reddedildi." }
if ($Python) {
    $python = $Python
} else {
    $python = Join-Path $kok ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) { throw "Sahneleme .venv python.exe yok." }
    $betik = Join-Path $kok "deploy\windows\Sentetik-MDORM.ps1"
    if (-not (Test-Path -LiteralPath $betik)) { throw "Sentetik betik yok." }
}
$adimlar = @("kuru", "yukle", "temizle")
if ($Islem) { $adimlar = @($Islem) }
if ($Python) {
    foreach ($adim in $adimlar) {
        if ($adim -eq "kuru") { $arg = "-m mdorm sentetik yukle --kuru --kurulum `"$kok`"" }
        elseif ($adim -eq "yukle") { $arg = "-m mdorm sentetik yukle --kurulum `"$kok`"" }
        else { $arg = "-m mdorm sentetik temizle --kurulum `"$kok`"" }
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $python
        $psi.Arguments = $arg
        $psi.UseShellExecute = $false
        $psi.WorkingDirectory = (Get-Location).Path
        foreach ($anahtar in @($psi.EnvironmentVariables.Keys)) {
            if ($anahtar -like "MDORM_*") { [void]$psi.EnvironmentVariables.Remove($anahtar) }
        }
        $surec = New-Object System.Diagnostics.Process
        $surec.StartInfo = $psi
        [void]$surec.Start()
        $surec.WaitForExit()
        if ($surec.ExitCode -ne 0) { throw "Sentetik komut kapandi." }
    }
} else {
    foreach ($adim in $adimlar) {
        & $betik -InstallRoot $kok -Islem $adim
    }
}
Write-Output "tamam"
