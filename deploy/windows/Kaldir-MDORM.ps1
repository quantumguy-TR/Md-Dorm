# Yalnız manifesti doğrulanmış MDORM-DEV kökünü siler. Başka hizmet durdurulmaz.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
if ((Test-Path -LiteralPath (Join-Path $RuntimeRoot "pgdata")) -or (Test-Path -LiteralPath (Join-Path $RuntimeRoot "pgsql"))) {
    throw "PostgreSQL proje kökü silinmez."
}
$split = Resolve-MdrmSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$manifestPath = [string]$split.manifest
if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Manifest yok. Silme yapılmadı." }
$manifest = (Read-MdrmUtf8Text -Path $manifestPath) | ConvertFrom-Json
if ($manifest.urun -ne "mdorm" -or $manifest.ortam -ne "DEV") { throw "Manifest MDORM DEV değil." }
if ($manifest.hizmet) { throw "Hizmet kaydı var. Bu betik hizmet silmez." }
if ([IO.Path]::GetFullPath([string]$manifest.kok) -ne [IO.Path]::GetFullPath([string]$split.runtime_root)) { throw "Manifest başka köke ait. Silinmedi." }
& (Join-Path $PSScriptRoot "Durdur-MDORM.ps1") -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
Remove-Item -LiteralPath ([string]$split.runtime_root) -Recurse -Force
Write-Output "Yalnız runtime kökü kaldırıldı. PG kökü duruyor."
