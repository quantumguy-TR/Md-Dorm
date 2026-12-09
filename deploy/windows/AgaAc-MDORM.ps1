# Yerinde yukseltme manifestosuna bagli ag acilisi. Varsayilan dinleme 127.0.0.1 kalir.
param(
    [Parameter(Mandatory = $true)][string]$InstallRoot,
    [Parameter(Mandatory = $true)][string]$DinlemeAdresi,
    [Parameter(Mandatory = $true)][string]$IzinliAg,
    [Parameter(Mandatory = $true)][string]$Program,
    [switch]$SifirAg,
    [switch]$Kapat
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$split = Resolve-MdrmSplitRoot -InstallRoot $InstallRoot
$manifestPath = [string]$split.manifest
$manifest = (Read-MdrmUtf8Text -Path $manifestPath) | ConvertFrom-Json
if ($manifest.yerinde_yukseltme -ne $true) { throw "Ag acilisi yerinde yukseltme manifestosu olmadan kapali." }
if ($null -eq $manifest.port -or [string]$manifest.port -eq "") { throw "Manifest portu yok. Ag acilmadi. 8741 varsayilmadi." }
$expected = Join-Path ([string]$split.runtime_root) ".venv\Scripts\python.exe"
if ([IO.Path]::GetFullPath($Program) -ne [IO.Path]::GetFullPath($expected)) { throw "Program kurulumun .venv python'u olmali. Sistem Python'u reddedildi." }
if ($Kapat) {
    if ($manifest.PSObject.Properties.Name -contains "ag") { [void]$manifest.PSObject.Properties.Remove("ag") }
    Write-MdrmAtomicText -Path $manifestPath -Text ($manifest | ConvertTo-Json -Depth 6)
    $kanit = Join-Path ([string]$split.runtime_root) "backup"
    & (Join-Path $PSScriptRoot "GuvenlikDuvari-MDORM.ps1") -Islem Kaldir -Port ([int]$manifest.port) -IzinliAg $IzinliAg -Program $Program -KanitDizini $kanit
    Write-Output "Ag kapatildi. Yalniz MDORM-8741-SirketAgi silindi."
    return
}
$facts = @{
    manifest = @{
        yerinde_yukseltme = $true
        yerinde_onay = [string]$manifest.yerinde_onay
        port = [int]$manifest.port
        veritabani = "mdorm_dev"
        kok = [string]$manifest.kok
        yerinde_prova_sha = [string]$manifest.yerinde_prova_sha
    }
    dinleme = $DinlemeAdresi
    izinli_ag = $IzinliAg
    kimlik = $true
    https = $true
    program = $Program
    sifir_ag = [bool]$SifirAg
} | ConvertTo-Json -Compress -Depth 6
$planRaw = Invoke-MdrmNative -FilePath $Program -ArgumentList @("-m","mdorm.cli","ag-plan") -StdinText $facts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "Ag acilisi kimlik dogrulama ve HTTPS olmadan kapali." }
$plan = $planRaw.Text | ConvertFrom-Json
if (-not $plan.uygun) { throw "Ag acilisi kimlik dogrulama ve HTTPS olmadan kapali." }
$secretDir = Join-Path $env:USERPROFILE "MDORM-STAGE\secrets"
$cert = Join-Path $secretDir "mdorm.crt"
$key = Join-Path $secretDir "mdorm.key"
if (-not (Test-Path -LiteralPath $cert) -or -not (Test-Path -LiteralPath $key)) { throw "Sertifika profilde yok. Ag acilmadi." }
[void]($manifest | Add-Member -NotePropertyName ag -NotePropertyValue @{
    acik = $true
    dinleme = [string]$plan.dinleme
    izinli_ag = @($plan.izinli_ag)
    kimlik = "mdm"
    https = $true
    program = $Program
    sifir_ag = [bool]$SifirAg
    sertifika = $cert
    anahtar = $key
} -Force)
Write-MdrmAtomicText -Path $manifestPath -Text ($manifest | ConvertTo-Json -Depth 6)
$kanit = Join-Path ([string]$split.runtime_root) "backup"
& (Join-Path $PSScriptRoot "GuvenlikDuvari-MDORM.ps1") -Islem Ekle -Port ([int]$manifest.port) -IzinliAg $IzinliAg -Program $Program -KanitDizini $kanit
Write-Output "Ag acildi. Istemci adresi manifestteki dinleme adresidir."
