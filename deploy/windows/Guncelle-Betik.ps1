# Kurulu MDORM-DEV içine yalnız listelenen kod dosyalarını kopyalar.
# .venv, incoming, pgdata, pgsql ve sırların üzerine yazmaz. Önce yedek alır.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$WorkspaceRoot,
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [Parameter(Mandatory = $true)][string]$StagingRoot
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$workspaceFull = [IO.Path]::GetFullPath($WorkspaceRoot)
$installFull = [IO.Path]::GetFullPath([string]$split.runtime_root)
$stagingFull = [IO.Path]::GetFullPath($StagingRoot)
if (-not (Test-MdrmAltYol -Child $installFull -Parent $workspaceFull)) {
    throw "Kurulum kökü çalışma alanının dışında."
}
if (-not (Test-MdrmAltYol -Child $stagingFull -Parent $workspaceFull)) {
    throw "Kaynak paket çalışma alanının dışında."
}
if ($installFull.Equals($stagingFull, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Kaynak ve kurulum kökü aynı. Kaplama yapılmadı."
}
foreach ($path in @($workspaceFull, $installFull, $stagingFull)) {
    Invoke-MdrmPathGuard -Path $path -Root $workspaceFull
}
$kaplamaOrtam = @{ PYTHONPATH = $stagingFull }
$files = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","from mdorm.overlay import OVERLAY_FILES; print('\n'.join(OVERLAY_FILES))") -ChildEnvironment $kaplamaOrtam -WorkingDirectory $stagingFull
if ($files.ExitCode -ne 0 -or -not $files.Text) { throw "Kaplama listesi okunamadı." }
$installedVersionRun = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.overlay","installed-version","--root",$installFull) -ChildEnvironment $kaplamaOrtam -WorkingDirectory $stagingFull
if ($installedVersionRun.ExitCode -ne 0) { throw "Kurulu sürüm okunamadı." }
$installedVersion = $installedVersionRun.Text.Trim()
if (-not $installedVersion) { $installedVersion = "bilinmiyor" }
$stagingVersionRun = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.overlay","package-version") -ChildEnvironment $kaplamaOrtam -WorkingDirectory $stagingFull
if ($stagingVersionRun.ExitCode -ne 0 -or -not $stagingVersionRun.Text) { throw "Paket sürümü okunamadı." }
$stagingVersion = $stagingVersionRun.Text.Trim()
$manifestPath = Join-Path $stagingFull ("deploy\windows\overlay-" + $stagingVersion + ".sha256")
if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Kaplama özet dosyası yok." }
$expected = @{}
Get-Content -LiteralPath $manifestPath | ForEach-Object {
    if ($_ -match "^([0-9a-fA-F]{64})\s+(.+)$") {
        $expected[$Matches[2].Replace("\", "/")] = $Matches[1].ToLower()
    }
}
$stamp = Get-Date -Format "yyyyMMddHHmmss"
$backupLeafRun = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.overlay","backup-name","--version",$installedVersion,"--stamp",$stamp) -ChildEnvironment $kaplamaOrtam -WorkingDirectory $stagingFull
if ($backupLeafRun.ExitCode -ne 0 -or -not $backupLeafRun.Text) { throw "Yedek adı okunamadı." }
$backupLeaf = $backupLeafRun.Text.Trim()
$backupRoot = Join-Path $installFull $backupLeaf
if (Test-Path -LiteralPath $backupRoot) { throw "Yedek klasörü zaten var. Üzerine yazılmadı." }
$added = New-Object System.Collections.Generic.List[string]
$changed = New-Object System.Collections.Generic.List[string]
$preserved = Join-Path $installFull "backup\0.1.1-20261108004200"
if ((Test-Path -LiteralPath $preserved) -and ($backupRoot -eq $preserved)) {
    throw "İlk yedek korunur. Yeni yedek adı çakıştı."
}
$plan = New-Object System.Collections.Generic.List[object]
foreach ($rel in ($files.Text -split "`n")) {
    if (-not $rel) { continue }
    if ($rel -match '(^|[\\/])(\.\.|secrets|incoming|pgdata|pgsql|\.venv)([\\/]|$)') {
        throw "Kaplama listesi yasak yol içeriyor: $rel"
    }
    $src = Join-Path $stagingFull ($rel -replace "/", "\")
    $dst = Join-Path $installFull ($rel -replace "/", "\")
    if (-not (Test-Path -LiteralPath $src)) { throw "Kaynak dosya yok: $rel" }
    $relKey = ($rel -replace "\\", "/")
    if (-not $expected.ContainsKey($relKey)) { throw "Özet listesinde yok: $rel" }
    Assert-MdrmOverlayKaynak -Source $src -ExpectedHash $expected[$relKey] -Relative $rel
    $srcItem = Get-Item -LiteralPath $src -Force
    if ($srcItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Kaynak yeniden ayrıştırma noktası: $rel" }
    $srcFull = [IO.Path]::GetFullPath($src)
    $dstFull = [IO.Path]::GetFullPath($dst)
    if (-not (Test-MdrmAltYol -Child $srcFull -Parent $stagingFull)) { throw "Kaynak kaçışı: $rel" }
    if (-not (Test-MdrmAltYol -Child $dstFull -Parent $installFull)) { throw "Hedef kaçışı: $rel" }
    if (Test-Path -LiteralPath $dst) {
        $dstItem = Get-Item -LiteralPath $dst -Force
        if ($dstItem.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Hedef yeniden ayrıştırma noktası: $rel" }
    }
    [void]$plan.Add(@{ Rel = $relKey; Src = $srcFull; Dst = $dstFull; Var = (Test-Path -LiteralPath $dst) })
}
New-Item -ItemType Directory -Force -Path $backupRoot | Out-Null
$eklenenDosya = Join-Path $backupRoot "eklenen.txt"
$degisenDosya = Join-Path $backupRoot "degisen.txt"
Write-MdrmAtomicText -Path $eklenenDosya -Text ""
Write-MdrmAtomicText -Path $degisenDosya -Text ""
$kokDosya = Join-Path $installFull "backup\kaplama-kok.txt"
Write-MdrmAtomicText -Path $kokDosya -Text ($backupRoot + "`n")
try {
# PowerShell 5.1 ve pwsh 7: @($genericList) "Argument types do not match" üretir (PowerShell issue 27558). ToArray her ikisinde de çalışır.
foreach ($item in $plan.ToArray()) {
    if (Test-MdrmProvaKaplamaKir -Relative ([string]$item.Rel) -InstallRoot $installFull) {
        Write-Output "Prova kaplama kirildi"
        throw ("Prova kaplama kirildi: " + [string]$item.Rel)
    }
    $relKey = [string]$item.Rel
    $srcFull = [string]$item.Src
    $dstFull = [string]$item.Dst
    if ($item.Var) {
        $bak = Join-Path $backupRoot ($relKey -replace "/", "\")
        $bakParent = Split-Path -Parent $bak
        if ($bakParent -and -not (Test-Path -LiteralPath $bakParent)) { New-Item -ItemType Directory -Force -Path $bakParent | Out-Null }
        Copy-Item -LiteralPath $dstFull -Destination $bak
        Add-MdrmKaplamaListe -Path $degisenDosya -Relative $relKey
        [void]$changed.Add($relKey)
    } else {
        Add-MdrmKaplamaListe -Path $eklenenDosya -Relative $relKey
        [void]$added.Add($relKey)
    }
    $dstParent = Split-Path -Parent $dstFull
    if ($dstParent -and -not (Test-Path -LiteralPath $dstParent)) { New-Item -ItemType Directory -Force -Path $dstParent | Out-Null }
    Copy-Item -LiteralPath $srcFull -Destination $dstFull
}
$kirHedef = Convert-MdrmRel -Text ([string]$env:MDORM_PROVA_KAPLAMADA_KIR)
if ($kirHedef -and (Test-MdrmProvaKaplamaKir -Relative $kirHedef -InstallRoot $installFull)) {
    Write-Output "Prova kaplama kirildi"
    throw ("Prova kaplama kirildi: " + $kirHedef)
}
} catch {
    Restore-MdrmKaplamaDosyalari -InstallRoot $installFull -BackupRoot $backupRoot
    throw
}
$kurulumManifest = Join-Path $installFull "install-manifest.json"
$overlaySrc = Join-Path $stagingFull ("deploy\windows\overlay-" + $stagingVersion + ".sha256")
$overlayDst = Join-Path $installFull ("deploy\windows\overlay-" + $stagingVersion + ".sha256")
if (-not (Test-Path -LiteralPath $overlaySrc)) { throw "Araç özeti yok. Kaplama yapılmadı." }
$manifestBak = Join-Path $backupRoot "install-manifest.json"
if (Test-Path -LiteralPath $kurulumManifest) { Copy-Item -LiteralPath $kurulumManifest -Destination $manifestBak -Force }
try {
    if (Test-Path -LiteralPath $kurulumManifest) {
        $govde = (Read-MdrmUtf8Text -Path $kurulumManifest) | ConvertFrom-Json
        if ($govde.PSObject.Properties.Name -contains "surum") { $govde.surum = $stagingVersion }
        else { [void]($govde | Add-Member -NotePropertyName surum -NotePropertyValue $stagingVersion -Force) }
        Write-MdrmAtomicText -Path $kurulumManifest -Text (($govde | ConvertTo-Json -Depth 8) + "`n")
    }
    Write-MdrmAtomicText -Path $eklenenDosya -Text (($added -join "`n") + "`n")
    Write-MdrmAtomicText -Path $degisenDosya -Text (($changed -join "`n") + "`n")
    Test-MdrmReparseChain -Path $overlaySrc -Mesaj "Araç özeti yeniden ayrıştırma noktası. Kaplama yapılmadı."
    Write-MdrmAtomicText -Path $overlayDst -Text ((Read-MdrmUtf8Text -Path $overlaySrc).TrimEnd() + "`n")
} catch {
    foreach ($relKey in @($changed)) {
        $bak = Join-Path $backupRoot ($relKey -replace "/", "\")
        $dst = Join-Path $installFull ($relKey -replace "/", "\")
        if (Test-Path -LiteralPath $bak) { Copy-Item -LiteralPath $bak -Destination $dst -Force }
    }
    foreach ($relKey in @($added)) {
        $dst = Join-Path $installFull ($relKey -replace "/", "\")
        if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }
    }
    if (Test-Path -LiteralPath $manifestBak) { Copy-Item -LiteralPath $manifestBak -Destination $kurulumManifest -Force }
    if (Test-Path -LiteralPath $overlayDst) {
        $yazilan = ""
        try { $yazilan = Read-MdrmUtf8Text -Path $overlayDst } catch { $yazilan = "" }
        $beklenen = ""
        try { $beklenen = Read-MdrmUtf8Text -Path $overlaySrc } catch { $beklenen = "" }
        if ($yazilan.Trim() -ne $beklenen.Trim()) { Remove-Item -LiteralPath $overlayDst -Force -ErrorAction SilentlyContinue }
    }
    throw ("KAPALI. Kod kopyası geri alındı. Manifesto ve araç özeti birlikte yazılmadı. " + $_.Exception.Message)
}
Write-Output "Kod dosyaları kopyalandı. Yedek: $backupRoot. Eklenen ve değişen envanteri yazıldı. Sır, veri ve sanal ortam değişmedi."
