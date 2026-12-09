# Kaplama geri dönüşü. Yalnız envanterdeki dosyalar. Kök silinmez.
# Veritabanı geri alınmaz. İş yazımı sonrası kayıpsız değildir.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$WorkspaceRoot,
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [Parameter(Mandatory = $true)][string]$BackupRoot
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$workspaceFull = [IO.Path]::GetFullPath($WorkspaceRoot)
$installFull = [IO.Path]::GetFullPath([string]$split.runtime_root)
$backupFull = [IO.Path]::GetFullPath($BackupRoot)
if (-not (Test-MdrmAltYol -Child $installFull -Parent $workspaceFull)) {
    throw "Kurulum kökü çalışma alanının dışında."
}
if (-not (Test-MdrmAltYol -Child $backupFull -Parent $installFull)) {
    throw "Envanter kurulum yedeğinin dışında."
}
Invoke-MdrmPathGuard -Path $workspaceFull -Root $workspaceFull
Invoke-MdrmPathGuard -Path $installFull -Root $workspaceFull
Invoke-MdrmPathGuard -Path $backupFull -Root $installFull
function Read-Inventory([string]$Name) {
    $path = Join-Path $backupFull $Name
    if (-not (Test-Path -LiteralPath $path)) { return @() }
    return @(Get-Content -LiteralPath $path | Where-Object { $_ })
}
function Test-Plan([string]$Relative, [string]$Kind) {
    $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.cutover import plan_overlay_rollback; from mdorm.machine_io import read_json_stdin, write_json; raw=read_json_stdin(); write_json(plan_overlay_rollback(raw['relative'], raw['kind']))") -StdinText (@{ relative = $Relative; kind = $Kind } | ConvertTo-Json -Compress) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Geri alma planı kapanmış: $Relative" }
    $plan = $raw.Text | ConvertFrom-Json
    if (-not $plan.uygun) { throw $plan.mesaj }
    return $plan
}
foreach ($rel in @(Read-Inventory "degisen.txt")) {
    $plan = Test-Plan $rel "degisen"
    $src = Join-Path $backupFull ($plan.mesaj -replace "/", "\")
    $dst = Join-Path $installFull ($plan.mesaj -replace "/", "\")
    if (-not (Test-MdrmAltYol -Child $src -Parent $backupFull)) { throw "Yedek kaçışı: $rel" }
    if (-not (Test-MdrmAltYol -Child $dst -Parent $installFull)) { throw "Hedef kaçışı: $rel" }
    Invoke-MdrmPathGuard -Path $src -Root $installFull
    Invoke-MdrmPathGuard -Path $dst -Root $installFull
    New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
    Copy-Item -LiteralPath $src -Destination $dst -Force
}
foreach ($rel in @(Read-Inventory "eklenen.txt")) {
    $plan = Test-Plan $rel "eklenen"
    $dst = Join-Path $installFull ($plan.mesaj -replace "/", "\")
    $full = [IO.Path]::GetFullPath($dst)
    if (-not (Test-MdrmAltYol -Child $full -Parent $installFull)) { throw "Silme kaçışı: $rel" }
    Invoke-MdrmPathGuard -Path $full -Root $installFull
    if (Test-Path -LiteralPath $full) { Remove-Item -LiteralPath $full -Force }
}
Write-Output "Kaplama envanteri geri alındı. Kök silinmedi."
