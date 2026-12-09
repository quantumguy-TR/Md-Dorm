# Yerinde yükseltme geri dönüşü. Kod envanteri ve mdorm_dev yedeği.
# Onay metni olmadan canlı veritabanına yazılmaz. Anahtar yazdırılmaz.
# Şifresiz döküm diskte kalmaz. pg_restore hatasında uygulama başlatılmaz.
# Etkileşimli istem yoktur. Anahtar çözme ve pg_restore zaman aşımıyla kapanır.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [string]$WorkspaceRoot = "",
    [string]$BackupFile = "",
    [string]$OncekiManifest = "",
    [string]$OnayMetni = "",
    [string]$AnahtarDosyasi = "",
    [string]$YedekSha256 = "",
    [string]$AclDosya = "",
    [ValidateRange(1, 7200)][int]$ZamanAsimiSaniye = 600,
    [switch]$YerindeGeriAl,
    [switch]$Kurtar
)
$ErrorActionPreference = "Stop"
$ConfirmPreference = "None"
if (-not $YerindeGeriAl -and -not $Kurtar) { throw "Yerinde geri alma -YerindeGeriAl veya -Kurtar ister. Yazılmadı." }
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
if ($Kurtar) {
    $split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
    $secretFile = [string]$split.secret_file
    try {
        Push-MdrmCallerEnv -Name "PYTHONPATH" -Value (Get-MdrmPackageRoot)
        Import-MdrmSecretEnv -Path $secretFile -Only @("PGPORT", "MDORM_PG_SUPER_PASSWORD")
        $facts = @{ host = "127.0.0.1"; port = [int]$env:PGPORT; psql = [string]$split.psql; super_user = "mdorm_bootstrap" } | ConvertTo-Json -Compress
        $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.gerial","kurtar") -StdinText $facts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
        if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Kurtarma yazilmadi." }
        $sonuc = $raw.Text | ConvertFrom-Json
        if (-not $sonuc.uygun) { throw $sonuc.mesaj }
        Write-Output $sonuc.mesaj
    } finally {
        Restore-MdrmCallerEnv
    }
    exit 0
}
if ([string]::IsNullOrWhiteSpace($AnahtarDosyasi)) {
    Write-Output "KALDI. Anahtar dosyası açık verilmedi. Örtük yol seçilmedi."
    exit 1
}
$anahtarYol = [IO.Path]::GetFullPath($AnahtarDosyasi)
if (-not (Test-Path -LiteralPath $anahtarYol)) {
    Write-Output "KALDI. Anahtar dosyası yok. Örtük yol seçilmedi."
    exit 1
}
if (-not $WorkspaceRoot -or -not $BackupFile -or -not $OncekiManifest -or -not $OnayMetni) { throw "Yerinde geri alma dosya ve onay metni ister." }
if ($YedekSha256) {
    if (-not (Test-Path -LiteralPath $BackupFile)) {
        Write-Output "KALDI. Yedek dosyası yok. Geri alma başlatılmadı."
        exit 1
    }
    $hesap = (Get-FileHash -LiteralPath $BackupFile -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hesap -ne $YedekSha256.Trim().ToLowerInvariant()) {
        Write-Output "KALDI. Yedek SHA uyuşmuyor. Geri alma başlatılmadı."
        exit 1
    }
}
$planRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.yerinde import plan_yerinde_restore; from mdorm.machine_io import read_json_stdin, write_json; raw=read_json_stdin(); write_json(plan_yerinde_restore(raw['database'], raw['onay_metni']))") -StdinText (@{ database = "mdorm_dev"; onay_metni = $OnayMetni } | ConvertTo-Json -Compress) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "Geri alma planı kapandı. Yazılmadı." }
$plan = $planRaw.Text | ConvertFrom-Json
if (-not $plan.uygun) { throw $plan.mesaj }
$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$secretFile = [string]$split.secret_file
if (-not (Test-Path -LiteralPath $secretFile) -or -not (Test-MdrmYukseltSirlari -Path $secretFile)) {
    Write-Output "KALDI. Geri alma sirri eksik. MDORM_PG_SUPER_PASSWORD, MDORM_DATABASE_URL_OWNER, MDORM_DB_OWNER_PASSWORD, MDORM_DB_APP_PASSWORD veya PGPORT yok. Veritabanina dokunulmadi."
    exit 1
}
if (-not $AclDosya -or -not (Test-Path -LiteralPath $AclDosya)) {
    Write-Output "KALDI. Uzanti anlik goruntusu yok. Geri alma baslamadi. Veritabanina dokunulmadi."
    exit 1
}
$kaplamaGeri = $false
$cikis = 1
$swapSide = ""
$superPw = $null
try {
    & (Join-Path $PSScriptRoot "Durdur-MDORM.ps1") -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -YerindePaket
    $kayitYok = $false
    try {
        $backupFull = Resolve-MdrmKaplamaKok -RuntimeRoot ([string]$split.runtime_root)
    } catch {
        if ([string]$_.Exception.Message -like "*Kaplama yedek yolu yok*") {
            $kayitYok = $true
            Write-Output "Kaplama baslamadi. Dosya degismedi."
        } else { throw }
    }
    if (-not $kayitYok) {
        & (Join-Path $PSScriptRoot "GeriAl-Kaplama.ps1") -WorkspaceRoot $WorkspaceRoot -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -BackupRoot $backupFull
        Restore-MdrmKaplamaDosyalari -InstallRoot ([string]$split.runtime_root) -BackupRoot $backupFull
        $kaplamaGeri = $true
        Write-Output "kaplama-kok.txt duruyor."
    }
    $secretFile = [string]$split.secret_file
    Import-MdrmSecretEnv -Path $secretFile -Only @("PGPORT", "MDORM_DB_OWNER_PASSWORD", "MDORM_PG_SUPER_PASSWORD", "MDORM_DATABASE_URL", "MDORM_DATABASE_URL_OWNER")
    $key = Read-MdrmKeyBytes -Path $anahtarYol
    if ($null -eq $key -or $key.Length -ne 32) { throw "KALDI. Yedek anahtarı çözülemedi. Canlı veritabanı geri alınmadı." }
    if (-not $env:PGPORT) { throw "KALDI. Proje PostgreSQL portu yok. Geri alma baglanmadi." }
    $plain = Join-Path ([string]$split.backup_dir) "yerinde-geri.dump"
    $sqlPath = Join-Path ([string]$split.backup_dir) "yerinde-geri.sql"
    $logPath = Join-Path ([string]$split.backup_dir) "pg-restore.log"
    Push-MdrmCallerEnv -Name "MDORM_BACKUP_IN" -Value ([IO.Path]::GetFullPath($BackupFile))
    Push-MdrmCallerEnv -Name "MDORM_BACKUP_OUT" -Value $plain
    Push-MdrmCallerEnv -Name "PYTHONPATH" -Value (Get-MdrmPackageRoot)
    $cozum = Invoke-MdrmKeyProcess -Executable (Get-MdrmChosenPython) -Arguments "-m mdorm.backupcrypto decrypt" -Key $key -TimeoutSec $ZamanAsimiSaniye
    Remove-Item Env:MDORM_BACKUP_IN -ErrorAction SilentlyContinue
    Remove-Item Env:MDORM_BACKUP_OUT -ErrorAction SilentlyContinue
    if ($cozum.ExitCode -ne 0) { throw "KALDI. Yedek çözülemedi. Canlı veritabanı geri alınmadı." }
    $superPw = [string]$env:MDORM_PG_SUPER_PASSWORD
    if (-not $env:MDORM_DATABASE_URL) { throw "KALDI. Uygulama baglantisi yok. Yetki denetlenmedi. ESIT denmedi." }
    $grantSql = Join-Path ([string]$split.backup_dir) "yerinde-onceki-grant.sql"
    if (-not (Test-Path -LiteralPath $grantSql)) { $grantSql = Join-Path ([string]$split.runtime_root) "deploy\sql\02_grant_app.sql" }
    if (-not (Test-Path -LiteralPath $grantSql)) { $grantSql = Join-Path (Get-MdrmPackageRoot) "deploy\sql\02_grant_app.sql" }
    if (-not $env:MDORM_DATABASE_URL_OWNER) { throw "KALDI. Sahip baglantisi yok. Yetki yazilmadi. ESIT denmedi." }
    $yukleme = Invoke-MdrmYerindeRestore -Psql ([string]$split.psql) -PgRestore ([string]$split.pg_restore) -PlainDump $plain -Port ([int]$env:PGPORT) -SuperPassword $superPw -OwnerPassword ([string]$env:MDORM_DB_OWNER_PASSWORD) -LogPath $logPath -SqlPath $sqlPath -GrantSql $grantSql -AppUrl ([string]$env:MDORM_DATABASE_URL) -OwnerUrl ([string]$env:MDORM_DATABASE_URL_OWNER) -AclDosya $AclDosya -TimeoutSec $ZamanAsimiSaniye
    $swapSide = [string]$yukleme.Side
    $facts = @{
        database = "mdorm_dev"
        side = $swapSide
        host = "127.0.0.1"
        port = [int]$env:PGPORT
        psql = [string]$split.psql
        sql_path = $sqlPath
        super_user = "mdorm_bootstrap"
        owner_user = "mdorm_owner"
    } | ConvertTo-Json -Compress
    $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.gerial","esitle") -StdinText $facts -TimeoutSec $ZamanAsimiSaniye -LogPath $logPath -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if (-not $raw.Text) { throw "KALDI. Geri alma ozeti yok. Gunluk: pg-restore.log. Uygulama baslatilmadi." }
    $sonuc = $raw.Text | ConvertFrom-Json
    if ($raw.ExitCode -ne 0 -or $sonuc.sonuc -ne "ESIT") { throw ("KALDI. Geri alma yedekle esit degil. " + [string]$sonuc.mesaj) }
    Write-Output ("Tablo " + $sonuc.tablo_sayisi + ", satir " + $sonuc.satir_sayisi + ". Sırlar yazdırılmadı.")
    if (-not $kayitYok -and -not $kaplamaGeri) { throw "KALDI. Kaplama dosyasi dogrulanmadan esit denmedi." }
    Copy-MdrmManifestAyrica -Source $OncekiManifest -Destination ([string]$split.manifest)
    Write-Output "Geri alma ESIT"
    $cikis = 0
} catch {
    $neden = [string]$_.Exception.Message
    $kurtarSatiri = "& `"" + (Join-Path $PSScriptRoot "GeriAl-Yerinde.ps1") + "`" -Kurtar -RuntimeRoot `"" + $RuntimeRoot + "`" -PgRoot `"" + $PgRoot + "`""
    if ($kaplamaGeri) {
        Write-Output ("KALDI. Kaplama geri alındı. Veritabanı tamamlanmadı. Neden: " + $neden)
        Write-Output $kurtarSatiri
    } elseif ($neden -like "KALDI*") {
        Write-Output $neden
    } else {
        Write-Output ("KALDI. Geri alma tamamlanmadı. Neden: " + $neden)
    }
    $cikis = 1
} finally {
    if ($swapSide -and $split -and $superPw -and $env:PGPORT) {
        try { Invoke-MdrmDropSwapDatabase -Psql ([string]$split.psql) -Port ([int]$env:PGPORT) -Side $swapSide -SuperPassword $superPw -LogPath (Join-Path ([string]$split.backup_dir) "pg-restore.log") -TimeoutSec 60 } catch { }
    }
    $superPw = $null
    if ($split) { Remove-MdrmPlainDump -Directory ([string]$split.backup_dir) }
    $key = $null
    Restore-MdrmCallerEnv
}
exit $cikis
