# Kurulu köke kod kaplaması. Varsayılan sahne kullanıcı profilindeki MDORM-STAGE klasörüdür. Başka uygulamanın sürecine dokunmaz.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$WorkspaceRoot,
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [Parameter(Mandatory = $true)][string]$StagingRoot
)
$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "Guncelle-Betik.ps1") -WorkspaceRoot $WorkspaceRoot -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -StagingRoot $StagingRoot
