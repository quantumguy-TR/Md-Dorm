# Bölünmüş kesim. Kod 0.1.3, şema 0026, manifesto yerinde, API yok.
# Geri: göç öncesi yedek ve 0.1.3. Tamamla: kaplama, sanal ortam ve yeni sürüm.
# Manifesto yalnız doğrulama bittikten sonra yazılır.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidateSet("Geri", "Tamamla")][string]$Mod,
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [Parameter(Mandatory = $true)][string]$WorkspaceRoot,
    [Parameter(Mandatory = $true)][string]$StagingRoot,
    [Parameter(Mandatory = $true)][string]$AnahtarDosyasi,
    [Parameter(Mandatory = $true)][string]$OnayMetni,
    [string]$BackupFile = "",
    [string]$YedekSha256 = "",
    [string]$OncekiManifest = ""
)
$ErrorActionPreference = "Stop"
$ConfirmPreference = "None"
if ($Mod -eq "Geri" -and $BackupFile -and -not (Test-Path -LiteralPath $BackupFile)) {
    Write-Output "KALDI. Yedek dosyasi yok. Veritabani yazilmadi."
    exit 1
}
if (-not (Test-Path -LiteralPath $AnahtarDosyasi)) {
    Write-Output "KALDI. Anahtar dosyasi yok. Yazilmadi."
    exit 1
}
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
function Wait-MdrmKurtarSaglik {
    param(
        [Parameter(Mandatory = $true)][string]$BeklenenSurum
    )
    $son = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $son) {
        try {
            $yanit = Invoke-WebRequest -Uri "http://127.0.0.1:8741/v1/health" -UseBasicParsing -TimeoutSec 3
            if ($yanit.StatusCode -eq 200) {
                $govde = $yanit.Content | ConvertFrom-Json
                if ([string]$govde.surum -eq $BeklenenSurum) { return $true }
            }
        } catch { }
        Start-Sleep -Seconds 1
    }
    return $false
}
Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$manifestPath = [string]$split.manifest
if (-not (Test-Path -LiteralPath $manifestPath)) { throw "KALDI. Kurulum manifestosu yok. Yazilmadi." }
$manifest = (Read-MdrmUtf8Text -Path $manifestPath) | ConvertFrom-Json
$surumRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s", "-m", "mdorm.overlay", "package-version") -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) } -WorkingDirectory (Get-MdrmPackageRoot)
if ($surumRaw.ExitCode -ne 0 -or -not $surumRaw.Text) { throw "KALDI. Paket surumu okunamadi." }
$paketSurum = $surumRaw.Text.Trim()
$facts = @{ mod = $(if ($Mod -eq "Geri") { "geri" } else { "tamamla" }); manifest = $manifest; paket_surum = $paketSurum } | ConvertTo-Json -Compress -Depth 8
$planRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s", "-c", "import json,sys; from mdorm.yerinde import plan_bolunme; from mdorm.machine_io import read_json_stdin, write_json; write_json(plan_bolunme(read_json_stdin()))") -StdinText $facts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "KALDI. Bolunme plani kapandi." }
$plan = $planRaw.Text | ConvertFrom-Json
if (-not $plan.uygun) { throw $plan.mesaj }
if ($Mod -eq "Geri") {
    $kayit = Resolve-MdrmYerindeYedek -BackupDir ([string]$split.backup_dir) -BackupFile $BackupFile -YedekSha256 $YedekSha256
    $onceki = Join-Path ([string]$split.backup_dir) "yerinde-onceki-manifest.json"
    if ($OncekiManifest) { $onceki = $OncekiManifest }
    if ($onceki -and ([IO.Path]::GetFullPath($onceki) -eq [IO.Path]::GetFullPath($manifestPath))) { $onceki = "" }
    & (Join-Path $PSScriptRoot "GeriAl-Yerinde.ps1") -YerindeGeriAl -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -WorkspaceRoot $WorkspaceRoot -BackupFile ([string]$kayit.yol) -OncekiManifest $onceki -OnayMetni $OnayMetni -AnahtarDosyasi $AnahtarDosyasi -YedekSha256 ([string]$kayit.sha256)
    if (-not $?) { throw "KALDI. Geri alma tamamlanmadi." }
    & (Join-Path $PSScriptRoot "Baslat-MDORM.ps1") -Port 8741 -Database "mdorm_dev" -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -OncekiCanli
    if (-not $?) { throw "KALDI. 0.1.3 baslamadi." }
    if (-not (Wait-MdrmKurtarSaglik -BeklenenSurum "0.1.3.dev0")) {
        Write-Output "KALDI. Geri alinan surum ayaga kalkmadi. Saglik 200 ve 0.1.3.dev0 donmedi."
        exit 1
    }
    exit 0
}
& (Join-Path $PSScriptRoot "Onkontrol-Venv.ps1") -RuntimeRoot $RuntimeRoot -StagingRoot $StagingRoot
& (Join-Path $PSScriptRoot "Guncelle-MDORM.ps1") -WorkspaceRoot $WorkspaceRoot -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -StagingRoot $StagingRoot
Write-MdrmAtomicText -Path $manifestPath -Text (($plan.manifest | ConvertTo-Json -Depth 8) + "`n")
& (Join-Path $PSScriptRoot "Baslat-MDORM.ps1") -Port 8741 -Database "mdorm_dev" -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
if (-not $?) { throw "KALDI. Yeni surum baslamadi." }
if (-not (Wait-MdrmKurtarSaglik -BeklenenSurum $paketSurum)) {
    Write-Output ("KALDI. Yeni surum ayaga kalkmadi. Saglik 200 ve beklenen surum donmedi: " + $paketSurum)
    exit 1
}
$kayitKok = Join-Path $RuntimeRoot "backup\kaplama-kok.txt"
if (Test-Path -LiteralPath $kayitKok) {
    Remove-Item -LiteralPath $kayitKok -Force
    Write-Output "kaplama-kok.txt silindi."
}
exit 0
