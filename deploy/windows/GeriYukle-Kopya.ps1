# Şifreli yedeği yalnız yeni mdorm_restore_ kopyasına açar.
# mdorm_owner ve mdorm_app yükseltilmez. Kopyayı mevcut süper kullanıcı bootstrap açar.
# Sırlar her çıkışta süreç ortamından silinir. mdorm_dev üzerine yazılmaz.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [Parameter(Mandatory = $true)][string]$BackupFile,
    [Parameter(Mandatory = $true)][string]$CopyName,
    [string]$AnahtarDosyasi = ""
)
$ErrorActionPreference = "Stop"
if ([string]::IsNullOrWhiteSpace($AnahtarDosyasi)) { throw "Anahtar dosyası açık verilmedi. Örtük yol seçilmedi. Yazılmadı." }
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")

$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$installFull = [IO.Path]::GetFullPath([string]$split.runtime_root)
Invoke-MdrmPathGuard -Path $installFull -Root $installFull
Invoke-MdrmPathGuard -Path ([string]$split.pgdata) -Root ([string]$split.pg_root)
if ($CopyName -match '^(mdorm_dev|mdorm_test|postgres|template0|template1)$') {
    throw "Canlı veya test veritabanının üzerine yazılmaz."
}
if ($CopyName -notmatch '^mdorm_restore_[a-z0-9_]{1,24}$') {
    throw "Kopya adı mdorm_restore_ ile başlamalıdır."
}
$secretFile = [string]$split.secret_file
if (-not (Test-Path -LiteralPath $secretFile)) { throw "Sır dosyası PG kökünde yok. Geri yükleme yapılmadı." }
$psql = [string]$split.psql
$restore = [string]$split.pg_restore
$python = [string]$split.python
$pgPrefix = [IO.Path]::GetFullPath([string]$split.pg_root).TrimEnd('\') + '\'
$runtimePrefix = $installFull.TrimEnd('\') + '\'
foreach ($tool in @($psql, $restore)) {
    if (-not (Test-Path -LiteralPath $tool)) { throw "Proje aracı yok. Kopya açılmadı." }
    if (-not ([IO.Path]::GetFullPath($tool).StartsWith($pgPrefix, [StringComparison]::OrdinalIgnoreCase))) {
        throw "Araç PG kökünün dışında. Kopya açılmadı."
    }
}
if (-not ([IO.Path]::GetFullPath($python).StartsWith($runtimePrefix, [StringComparison]::OrdinalIgnoreCase))) {
    throw "Runtime Python PG veya canlı kökten seçilemez. Kopya açılmadı."
}
$backupFull = [IO.Path]::GetFullPath($BackupFile)
$backupDir = [IO.Path]::GetFullPath((Join-Path $installFull "backup"))
if (-not $backupFull.StartsWith($backupDir.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw "Yedek backup klasörünün dışında."
}
$plain = Join-Path $backupDir ("restore-" + $CopyName + ".dump")
$list = Join-Path $backupDir ("restore-" + $CopyName + ".list")
$created = $false
$bootstrapPw = $null
try {
    Import-MdrmSecretEnv -Path $secretFile
    $key = Read-MdrmKeyBytes -Path $AnahtarDosyasi
    if ($null -eq $key -or $key.Length -ne 32) { throw "Yedek anahtarı yok. Geri yükleme yapılmadı." }
    if (-not $env:MDORM_PG_SUPER_PASSWORD) { throw "Proje bootstrap sırı yok. Kopya açılmadı. Yetki yükseltilmedi." }
    $bootstrapPw = [string]$env:MDORM_PG_SUPER_PASSWORD
    Remove-Item Env:MDORM_PG_SUPER_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:MDORM_DATABASE_URL_OWNER -ErrorAction SilentlyContinue
    if (-not $env:PGPORT) { throw "Proje PostgreSQL portu yok. Kopya açılmadı." }
    if ($env:PGPORT -in @("80", "443", "8000", "8800")) { throw "Bu port başka uygulamaya ait. Kopya açılmadı." }
    $expectedData = [IO.Path]::GetFullPath([string]$split.pgdata)
    Push-MdrmCallerEnv -Name "PGPASSWORD" -Value ([string]$bootstrapPw)
    $probe = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-At","-F","|","-c","SELECT current_setting('port'), current_setting('data_directory'), coalesce(inet_server_addr()::text, '')")
    if ($probe.ExitCode -ne 0 -or -not $probe.Text) { throw "Admin bağlantısı doğrulanamadı. Kopya açılmadı. Yetki yükseltilmedi." }
    $parts = $probe.Text.Split("|")
    $roles = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-At","-F","|","-c","SELECT rolname, rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname IN ('mdorm_bootstrap','mdorm_owner','mdorm_app') ORDER BY rolname")
    if ($roles.ExitCode -ne 0) { throw "Küme rolü okunamadı. Kopya açılmadı. Yetki yükseltilmedi." }
    $member = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-At","-c","SELECT pg_has_role('mdorm_bootstrap', 'mdorm_owner', 'MEMBER') AND NOT rolsuper FROM pg_roles WHERE rolname = 'mdorm_bootstrap'")
    if ($member.ExitCode -ne 0) { throw "Küme rolü okunamadı. Kopya açılmadı. Yetki yükseltilmedi." }
    $exists = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-At","-c","SELECT 1 FROM pg_database WHERE datname = '$CopyName'")
    if ($exists.ExitCode -ne 0) { throw "Küme rolü okunamadı. Kopya açılmadı. Yetki yükseltilmedi." }
    $roleMap = @{}
    foreach ($line in ($roles.Text -split "`n")) {
        if (-not $line) { continue }
        $col = $line.Split("|")
        if ($col.Length -lt 4) { continue }
        $roleMap[$col[0]] = @{ super = ($col[1] -eq "t"); createdb = ($col[2] -eq "t"); createrole = ($col[3] -eq "t") }
    }
    $boot = $roleMap["mdorm_bootstrap"]
    $owner = $roleMap["mdorm_owner"]
    $app = $roleMap["mdorm_app"]
    if (-not $boot -or -not $owner -or -not $app) { throw "Proje rolleri eksik. Kopya açılmadı. Yetki yükseltilmedi." }
    $facts = @{
        copy_name = $CopyName
        host = "127.0.0.1"
        port = [int]$parts[0]
        project_port = [int]$env:PGPORT
        server_addr = [string]$parts[2]
        data_directory = [string]$parts[1]
        expected_data_directory = $expectedData
        pg_root = [string]$split.pg_root
        runtime_root = [string]$split.runtime_root
        bootstrap_password_present = $true
        bootstrap_user = "mdorm_bootstrap"
        bootstrap_super = [bool]$boot.super
        bootstrap_createdb = [bool]$boot.createdb
        bootstrap_member_of_owner = ($member.Text.Trim() -eq "t")
        owner_super = [bool]$owner.super
        owner_createdb = [bool]$owner.createdb
        owner_createrole = [bool]$owner.createrole
        app_super = [bool]$app.super
        app_createdb = [bool]$app.createdb
        app_createrole = [bool]$app.createrole
        database_exists = [bool]($exists.Text.Trim())
    } | ConvertTo-Json -Compress
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    Push-MdrmCallerEnv -Name "PYTHONPATH" -Value (Get-MdrmPackageRoot)
    $planRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.restore_copy","plan") -StdinText $facts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "Kopya planı kapandı. Yetki yükseltilmedi." }
    $plan = $planRaw.Text | ConvertFrom-Json
    if (-not $plan.uygun) { throw $plan.mesaj }
    if ($plan.olusturan -ne "mdorm_bootstrap" -or $plan.yukleyen -ne "mdorm_owner" -or $plan.yetki_yukseltme) {
        throw "Plan dar yetkiyi bozuyor. Çalıştırılmadı."
    }
    if ($plan.sql -notmatch "^CREATE DATABASE $CopyName OWNER mdorm_owner ") {
        throw "Kopya ifadesi beklenen ad değil. Çalıştırılmadı."
    }
    if ($plan.sql -match "mdorm_dev|ALTER ROLE|DROP DATABASE|CREATEDB") {
        throw "Kopya ifadesi canlı adı veya yetki değişimi taşıyor. Çalıştırılmadı."
    }
    Push-MdrmCallerEnv -Name "MDORM_BACKUP_IN" -Value $backupFull
    Push-MdrmCallerEnv -Name "MDORM_BACKUP_OUT" -Value $plain
    $cozum = Invoke-MdrmKeyProcess -Executable $python -Arguments "-m mdorm.backupcrypto decrypt" -Key $key
    if ($cozum.ExitCode -ne 0) { throw "Yedek çözülemedi. Kopya açılmadı." }
    Push-MdrmCallerEnv -Name "PGPASSWORD" -Value ([string]$bootstrapPw)
    $mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-c",[string]$plan.sql)
    if ($mdrmNative.ExitCode -ne 0) { throw "Kopya veritabanı açılmadı. mdorm_dev değiştirilmedi." }
    $created = $true
    foreach ($ext in @($plan.uzantilar)) {
        if ($ext -notin @("pg_trgm", "unaccent", "btree_gist", "pgcrypto")) { throw "Uzantı listesi proje dışıdır. Kurulmadı." }
        $mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d",$CopyName,"-v","ON_ERROR_STOP=1","-c","CREATE EXTENSION IF NOT EXISTS $ext")
        if ($mdrmNative.ExitCode -ne 0) { throw "Kopya uzantısı açılmadı. mdorm_dev değiştirilmedi." }
    }
    $mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-c","REVOKE ALL ON DATABASE $CopyName FROM PUBLIC; GRANT CONNECT, TEMP ON DATABASE $CopyName TO mdorm_owner")
    if ($mdrmNative.ExitCode -ne 0) { throw "Kopya bağlantı yetkisi daraltılamadı. mdorm_dev değiştirilmedi." }
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    $liste = Invoke-MdrmNative -FilePath $restore -ArgumentList @("-l",$plain)
    if ($liste.ExitCode -ne 0) { throw "Kopya listesi okunamadı. mdorm_dev değiştirilmedi." }
    $filtered = Invoke-MdrmNative -FilePath $python -ArgumentList @("-s","-m","mdorm.restore_copy","filter-list") -StdinText ([string]$liste.Text) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($filtered.ExitCode -ne 0 -or -not $filtered.Text) { throw "Kopya listesi süzülemedi. mdorm_dev değiştirilmedi." }
    Set-Content -LiteralPath $list -Value $filtered.Text -Encoding ascii
    Push-MdrmCallerEnv -Name "PGPASSWORD" -Value ([string]$env:MDORM_DB_OWNER_PASSWORD)
    $mdrmNative = Invoke-MdrmNative -FilePath $restore -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_owner","-d",$CopyName,"--no-owner","--no-privileges","-L",$list,$plain)
    if ($mdrmNative.ExitCode -ne 0) { throw "Kopyaya yükleme başarısız. mdorm_dev değiştirilmedi." }
} catch {
    if ($created) {
        Push-MdrmCallerEnv -Name "PGPASSWORD" -Value ([string]$bootstrapPw)
        $cleanupRaw = Invoke-MdrmNative -FilePath $python -ArgumentList @("-s","-m","mdorm.restore_copy","cleanup-plan") -StdinText (@{ copy_name = $CopyName; created_by_this_run = $true } | ConvertTo-Json -Compress) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
        $cleanup = $null
        if ($cleanupRaw.ExitCode -eq 0 -and $cleanupRaw.Text) { $cleanup = $cleanupRaw.Text | ConvertFrom-Json }
        $dropped = $false
        if ($cleanup -and $cleanup.uygun -and $cleanup.terminate_sql -notmatch "mdorm_dev" -and $cleanup.drop_sql -notmatch "mdorm_dev") {
            $mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-c",[string]$cleanup.terminate_sql)
            $mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-c",[string]$cleanup.drop_sql)
            $dropCode = $mdrmNative.ExitCode
            $still = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d","postgres","-At","-c","SELECT datname FROM pg_database WHERE datname = '$CopyName'")
            if ($dropCode -eq 0 -and -not $still.Text) { $dropped = $true }
        }
        $ilk = $_.Exception.Message
        if (-not $dropped) {
            throw "Kopya düşürülemedi ve duruyor: $CopyName. Temizlenmiş sayılmaz. mdorm_dev değiştirilmedi. İlk hata: $ilk"
        }
        throw "Yükleme başarısız. Yeni kopya düşürüldü. mdorm_dev değiştirilmedi. İlk hata: $ilk"
    }
    throw
} finally {
    if (Test-Path -LiteralPath $plain) { Remove-Item -LiteralPath $plain -Force -ErrorAction SilentlyContinue }
    if (Test-Path -LiteralPath $list) { Remove-Item -LiteralPath $list -Force -ErrorAction SilentlyContinue }
    $bootstrapPw = $null
    $key = $null
    Restore-MdrmCallerEnv
}
Write-Output "Yedek yalnız kopyaya açıldı. Sahip rolü yükseltilmedi. Canlı veritabanı değişmedi."
