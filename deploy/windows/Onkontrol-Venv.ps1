# Göçten önce kurulum sanal ortamı. Tekerlek deposu çevrimdışı. Veritabanına dokunulmaz.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$StagingRoot
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
$python = Get-MdrmInstallPython -RuntimeRoot $RuntimeRoot
$paket = [IO.Path]::GetFullPath($StagingRoot)
$house = Join-Path $paket "deploy\wheelhouse"
$linuxHouse = Join-Path $paket "deploy\wheelhouse-linux"
$req = Join-Path $paket "requirements.lock"
if (-not (Test-Path -LiteralPath $house)) { throw "KALDI. Tekerlek deposu yok. Göç başlamadı. Veritabanı değişmedi." }
if (-not (Test-Path -LiteralPath $req)) { throw "KALDI. requirements.lock yok. Göç başlamadı. Veritabanı değişmedi." }
$eksik = Invoke-MdrmNative -FilePath $python -ArgumentList @("-s", "-m", "mdorm.wheelhouse", $paket) -TimeoutSec 120 -WorkingDirectory $paket -ChildEnvironment @{ PYTHONPATH = $paket; PYTHONNOUSERSITE = "1" }
if ($eksik.ExitCode -ne 0) {
    $metin = ([string]$eksik.Text).Trim()
    if ($metin) { Write-Output $metin }
    if (-not $metin) { $metin = "Tekerlek yok. Göç başlamadı. Veritabanı değişmedi." }
    throw ("KALDI. " + $metin)
}
$baglar = @("--find-links", $house)
if (Test-Path -LiteralPath $linuxHouse) { $baglar += @("--find-links", $linuxHouse) }
$kur = Invoke-MdrmNative -FilePath $python -ArgumentList (@(
    "-m", "pip", "install", "--require-virtualenv", "--disable-pip-version-check",
    "--no-index"
) + $baglar + @("-r", $req)) -TimeoutSec 7200 -WorkingDirectory $paket
if ($kur.ExitCode -ne 0) {
    $pipMetin = ([string]$kur.Text).Trim()
    if ($pipMetin) { Write-Output $pipMetin }
    throw "KALDI. Sanal ortam çevrimdışı kurulamadı. Göç başlamadı. Veritabanı değişmedi."
}
$denetim = Invoke-MdrmNative -FilePath $python -ArgumentList @("-s", "-m", "mdorm.runtime_check") -TimeoutSec 180 -WorkingDirectory $paket -ChildEnvironment @{ PYTHONPATH = $paket; PYTHONNOUSERSITE = "1" }
if ($denetim.ExitCode -ne 0) {
    $metin = [string]$denetim.Text
    if (-not $metin) { $metin = "Yeni sürüm açılmıyor. Göç başlamadı. Veritabanı değişmedi." }
    throw ("KALDI. " + $metin)
}
Write-Output "Sanal ortam tekerlek deposundan doğrulandı. Yeni sürüm modülleri açıldı. Göç henüz yok."
