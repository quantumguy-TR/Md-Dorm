# Proje içi PostgreSQL ve API. Otomatik başlangıç yok. Yalnız 127.0.0.1.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$Database,
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [switch]$OncekiCanli
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
if ((Get-MdrmListeningPorts) -contains $Port) { throw "Uygulama portu dolu." }
$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$earlyManifest = $null
if (Test-Path -LiteralPath ([string]$split.manifest)) {
    $earlyManifest = (Read-MdrmUtf8Text -Path ([string]$split.manifest)) | ConvertFrom-Json
}
$yerinde = $false
$onceki = $false
if ($OncekiCanli) {
    if ($Port -ne 8741 -or $Database -ne "mdorm_dev") { throw "Önceki canlı yalnız 8741 ve mdorm_dev ile başlar." }
    if ($null -eq $earlyManifest) { throw "Kurulum manifestosu yok. 0.1.3 başlatılmadı." }
    $oncekiFacts = @{ manifest = $earlyManifest; runtime_root = [string]$split.runtime_root } | ConvertTo-Json -Compress -Depth 6
    $oncekiRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.yerinde import plan_onceki_canli; from mdorm.machine_io import read_json_stdin, write_json; write_json(plan_onceki_canli(read_json_stdin()))") -StdinText $oncekiFacts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($oncekiRaw.ExitCode -ne 0 -or -not $oncekiRaw.Text) { throw "0.1.3 başlatma kapısı kapandı." }
    $oncekiPlan = $oncekiRaw.Text | ConvertFrom-Json
    if (-not $oncekiPlan.uygun) { throw $oncekiPlan.mesaj }
    $onceki = $true
}
$kayitliPort = $null
if ($null -ne $earlyManifest -and $null -ne $earlyManifest.port -and [string]$earlyManifest.port -ne "") { $kayitliPort = [int]$earlyManifest.port }
if ($null -ne $earlyManifest -and $earlyManifest.yerinde_yukseltme -eq $true -and [int]$earlyManifest.port -eq $Port -and [string]$earlyManifest.veritabani -eq "mdorm_dev" -and [string]$earlyManifest.yerinde_onay -eq "MDORM yerinde yukseltme 0.1.3 mdorm_dev 8741") {
    $yerinde = $true
}
if (-not $onceki -and ($Port -eq 8741 -or $Database -eq "mdorm_dev")) {
    if (-not $yerinde -or $Port -ne $kayitliPort -or $Database -ne "mdorm_dev") { throw "Bu port kullanılamaz." }
} elseif (-not $onceki -and ($Port -in 80, 443, 8000, 8800, 55432)) {
    throw "Bu port kullanılamaz."
}
$pgctl = [string]$split.pg_ctl
$data = [string]$split.pgdata
$run = [string]$split.run_dir
$python = [string]$split.python
Invoke-MdrmPathGuard -Path ([string]$split.runtime_root) -Root ([string]$split.runtime_root)
Invoke-MdrmPathGuard -Path $data -Root ([string]$split.pg_root)
Invoke-MdrmPathGuard -Path $pgctl -Root ([string]$split.pg_root)
Invoke-MdrmPathGuard -Path $python -Root ([string]$split.runtime_root)
Assert-MdrmUpgradeWrite -Path (Join-Path $run "app.pid") -Split $split
if (-not (Test-Path -LiteralPath $run)) { New-Item -ItemType Directory -Path $run | Out-Null }
$mdrmNative = Invoke-MdrmNative -FilePath $pgctl -ArgumentList @("-D",$data,"status")
$pgStatus = $mdrmNative.ExitCode
$kumeCalisiyor = Test-MdrmInstalledClusterRunning -DataDirectory $data
if ($pgStatus -eq 0 -or $kumeCalisiyor) {
    Write-Output "Proje PostgreSQL bu pgdata üzerinde çalışıyor. Yeniden başlatılmadı."
} elseif ($pgStatus -eq 3) {
    $log = Join-Path $run "postgres.log"
    Assert-MdrmUpgradeWrite -Path $log -Split $split
    $basla = Invoke-MdrmServiceStart -FilePath $pgctl -ArgumentList @("-D",$data,"-l",$log,"start")
    if ($basla.ExitCode -ne 0) { throw "PostgreSQL başlatılamadı." }
} else {
    throw "Küme durumu belirsiz. pg_ctl start çağrılmadı. PostgreSQL durdurulmadı ve API açılmadı."
}
$secretFile = [string]$split.secret_file
$allow = @{}
Get-Content -LiteralPath $secretFile | ForEach-Object {
    if ($_ -match "^(MDORM_DATABASE_URL|MDORM_ENV|MDORM_ALLOW_SYNTHETIC_OIDC|MDORM_HOST|MDORM_BIND_NON_LOOPBACK|MDORM_LOGO_WRITE_ENABLED|MDORM_EXTERNAL_LIVE_CALLS)=(.*)$") {
        $allow[$Matches[1]] = $Matches[2]
    }
}
if (-not $allow["MDORM_DATABASE_URL"]) { throw "Uygulama bağlantısı yok. Admin sırı runtime'a taşınmadı." }
$confPath = Join-Path $data "postgresql.conf"
if (-not (Test-Path -LiteralPath $confPath)) { throw "PG kökünde postgresql.conf yok. Kalıtsal PGPORT kullanılmadı." }
$portRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import os; from pathlib import Path; from mdorm.roots import read_cluster_port; from mdorm.machine_io import read_json_stdin, write_json; write_json(read_cluster_port(Path(os.environ['MDORM_PG_CONF']).read_text(encoding='utf-8', errors='replace')))") -ChildEnvironment @{ MDORM_PG_CONF = $confPath; PYTHONPATH = (Get-MdrmPackageRoot) }
if ($portRaw.ExitCode -ne 0 -or -not $portRaw.Text) { throw "PG kökünün portu okunamadı. Kalıtsal PGPORT kullanılmadı." }
$pgPlan = $portRaw.Text | ConvertFrom-Json
if (-not $pgPlan.uygun) { throw $pgPlan.mesaj }
Wait-MdrmPgReady -PgIsReady (Join-Path (Split-Path -Parent $pgctl) "pg_isready.exe") -Port ([int]$pgPlan.port)
if ($onceki) {
    if ([string]$allow["MDORM_DATABASE_URL"] -notmatch "/mdorm_dev(\?|$)") { throw "Önceki canlı bağlantısı mdorm_dev değil." }
}
$oncekiAg = $onceki -and $null -ne $earlyManifest -and $null -ne $earlyManifest.ag -and $earlyManifest.ag.acik -eq $true
if ($onceki -and -not $oncekiAg) {
    $appEnv = $null
} else {
$payload = @{ source = $allow; database = $Database; port = $Port; pg_port = [int]$pgPlan.port; runtime_root = [string]$split.runtime_root } | ConvertTo-Json -Compress
if ($yerinde) {
    $manifestPayload = @{ yerinde_yukseltme = $true; yerinde_onay = [string]$earlyManifest.yerinde_onay; port = $Port; veritabani = "mdorm_dev"; kok = [string]$earlyManifest.kok; yerinde_prova_sha = [string]$earlyManifest.yerinde_prova_sha }
    if ($null -ne $earlyManifest.ag -and $earlyManifest.ag.acik -eq $true) {
        $manifestPayload.ag = @{ acik = $true; dinleme = [string]$earlyManifest.ag.dinleme; izinli_ag = @($earlyManifest.ag.izinli_ag); kimlik = [string]$earlyManifest.ag.kimlik; https = $true; program = [string]$earlyManifest.ag.program; sifir_ag = ($earlyManifest.ag.sifir_ag -eq $true); sertifika = [string]$earlyManifest.ag.sertifika; anahtar = [string]$earlyManifest.ag.anahtar }
    }
    $payload = @{ source = $allow; database = $Database; port = $Port; pg_port = [int]$pgPlan.port; runtime_root = [string]$split.runtime_root; manifest = $manifestPayload } | ConvertTo-Json -Compress -Depth 6
} elseif ($oncekiAg) {
    $manifestPayload = @{ yerinde_yukseltme = $true; yerinde_onay = [string]$earlyManifest.yerinde_onay; port = $Port; veritabani = "mdorm_dev"; kok = [string]$earlyManifest.kok; yerinde_prova_sha = [string]$earlyManifest.yerinde_prova_sha; ag = @{ acik = $true; dinleme = [string]$earlyManifest.ag.dinleme; izinli_ag = @($earlyManifest.ag.izinli_ag); kimlik = [string]$earlyManifest.ag.kimlik; https = $true; program = [string]$earlyManifest.ag.program; sifir_ag = ($earlyManifest.ag.sifir_ag -eq $true); sertifika = [string]$earlyManifest.ag.sertifika; anahtar = [string]$earlyManifest.ag.anahtar } }
    $payload = @{ source = $allow; database = $Database; port = $Port; pg_port = [int]$pgPlan.port; runtime_root = [string]$split.runtime_root; manifest = $manifestPayload } | ConvertTo-Json -Compress -Depth 6
}
$envJson = Invoke-MdrmNative -FilePath $python -ArgumentList @("-m","mdorm.roots","app-env") -StdinText $payload -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
if ($envJson.ExitCode -ne 0 -or -not $envJson.Text) { throw "Uygulama ortamı kapandı. Süreç açılmadı." }
$appEnv = $envJson.Text | ConvertFrom-Json
if (-not $appEnv.uygun) { throw $appEnv.mesaj }
}
$outLog = Join-Path $run "app.log"
$errLog = Join-Path $run "app.err"
Assert-MdrmUpgradeWrite -Path $outLog -Split $split
try {
    $biletDosya = Join-Path ([string]$split.runtime_root) "sir\karar.bilet"
    foreach ($name in @("PGPASSWORD", "MDORM_PG_SUPER_PASSWORD", "MDORM_DATABASE_URL_OWNER", "MDORM_DB_OWNER_PASSWORD", "MDORM_DB_APP_PASSWORD", "MDORM_BACKUP_KEY", "MDORM_KARAR_BILET")) {
        if (Test-Path "Env:$name") { Push-MdrmCallerEnv -Name $name -Value ([string](Get-Item "Env:$name").Value) }
        Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue
    }
    if ($onceki -and $null -eq $appEnv) {
        $allow.Keys | ForEach-Object { Push-MdrmCallerEnv -Name $_ -Value ([string]$allow[$_]) }
        Push-MdrmCallerEnv -Name "MDORM_PORT" -Value "8741"
        Push-MdrmCallerEnv -Name "MDORM_HOST" -Value "127.0.0.1"
        Push-MdrmCallerEnv -Name "MDORM_ENV" -Value "DEV"
        Push-MdrmCallerEnv -Name "PYTHONPATH" -Value ([string]$split.runtime_root)
    } else {
        $appEnv.env.PSObject.Properties | ForEach-Object { Push-MdrmCallerEnv -Name $_.Name -Value ([string]$_.Value) }
        Push-MdrmCallerEnv -Name "PYTHONPATH" -Value ([string]$split.runtime_root)
        if (Test-Path -LiteralPath $biletDosya) {
            if (Test-MdrmWindows) { Protect-MdrmPrivateFile -Path $biletDosya }
            Push-MdrmCallerEnv -Name "MDORM_KARAR_BILET_DOSYA" -Value $biletDosya
        }
        $saglikDosya = Join-Path ([string]$split.runtime_root) "sir\saglik.bilet"
        if (Test-Path -LiteralPath $saglikDosya) {
            Push-MdrmCallerEnv -Name "MDORM_SAGLIK_BILET_DOSYA" -Value $saglikDosya
        }
    }
    foreach ($name in @("PGHOST", "PGHOSTADDR", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD", "PGPASSFILE", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS", "PGAPPNAME", "PGSSLMODE", "PGSYSCONFDIR")) {
        if (Test-Path "Env:$name") { Push-MdrmCallerEnv -Name $name -Value ([string](Get-Item "Env:$name").Value) }
        Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue
    }
    Push-MdrmCallerEnv -Name "PGHOST" -Value "127.0.0.1"
    Push-MdrmCallerEnv -Name "PGPORT" -Value ([string]$pgPlan.port)
    $manifest = (Read-MdrmUtf8Text -Path ([string]$split.manifest)) | ConvertFrom-Json
    if (-not $manifest.kok -or -not $manifest.port) { throw "Manifest kökü veya portu yok. Süreç açılmadı." }
    if ($yerinde) {
        Save-MdrmLaunchPort -RuntimeRoot ([string]$split.runtime_root) -Port $Port -ManifestPort ([int]$manifest.port) -ManifestRoot ([string]$manifest.kok) -YerindeManifest $earlyManifest
    } elseif ($onceki) {
        Save-MdrmLaunchPort -RuntimeRoot ([string]$split.runtime_root) -Port $Port -ManifestPort ([int]$manifest.port) -ManifestRoot ([string]$manifest.kok) -OncekiCanli
    } else {
        Save-MdrmLaunchPort -RuntimeRoot ([string]$split.runtime_root) -Port $Port -ManifestPort ([int]$manifest.port) -ManifestRoot ([string]$manifest.kok)
    }
    Clear-MdrmProvaOrtami
    $started = $false
    try {
        if (Test-MdrmWindows) {
            $proc = Start-Process -FilePath $python -ArgumentList @("-m", "mdorm.cli", "serve") -WorkingDirectory ([string]$split.runtime_root) -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
        } else {
            $proc = Start-Process -FilePath $python -ArgumentList @("-m", "mdorm.cli", "serve") -WorkingDirectory ([string]$split.runtime_root) -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
        }
        $started = $true
    } catch {
        if (-not $started) { Remove-Item -LiteralPath (Join-Path $run "app.launch") -Force -ErrorAction SilentlyContinue }
        throw
    }
} finally {
    Restore-MdrmCallerEnv
}
Start-Sleep -Seconds 2
if ($proc.HasExited) {
    $hataMetin = ""
    if (Test-Path -LiteralPath $errLog) { $hataMetin = [IO.File]::ReadAllText($errLog) }
    if ($hataMetin -match "GRANT_EKSIK") { throw "GRANT_EKSIK. Uygulama başlatılmadı. 02_grant_app.sql yeniden uygulanmalı." }
    throw "Uygulama süreci açılışta kapandı. Başlatma tamam sayılmadı."
}
Set-Content -LiteralPath (Join-Path $run "app.pid") -Value $proc.Id -Encoding ascii
$created = $null
if (Get-Command Get-CimInstance -ErrorAction SilentlyContinue) {
    $created = (Get-CimInstance -Query "SELECT ProcessId, CreationDate FROM Win32_Process WHERE ProcessId = $([int]$proc.Id)").CreationDate
}
if ($created) { Set-Content -LiteralPath (Join-Path $run "app.started") -Value $created.ToUniversalTime().ToString("o") -Encoding ascii }
Write-Output "Runtime süreçleri elle başlatıldı. PID dosyası runtime kökünde. PostgreSQL yeniden başlatılmadıysa dokunulmadı."
