# Proje içi taşınabilir PostgreSQL 16. Windows hizmeti kurmaz.
# Yarım kalmış incoming ve doğrulanmış zip korunur. SCRAM, yalnız 127.0.0.1.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidateSet("DEV")][string]$Env,
    [Parameter(Mandatory = $true)][int]$PgPort,
    [Parameter(Mandatory = $true)][string]$ArchiveSha256,
    [string]$WorkspaceRoot,
    [string]$InstallRoot,
    [string]$ArchivePath,
    [switch]$AllowDownload
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$explicit = $PSBoundParameters.ContainsKey("WorkspaceRoot")
if (-not $explicit) {
    if (-not $env:USERPROFILE) { throw "USERPROFILE yok. Varsayılan sahne kurulamaz." }
    $WorkspaceRoot = Join-Path $env:USERPROFILE "MDORM-STAGE"
}
if (-not $InstallRoot) { $InstallRoot = Join-Path $WorkspaceRoot "MDORM-DEV" }
if (-not (Test-Path -LiteralPath (Join-Path $InstallRoot "install-manifest.json"))) {
    throw "Kurulum kökünde manifest yok. Kur-MDORM.ps1 -Apply yeniden çalıştırılmayacak."
}
Invoke-MdrmPolicy -WorkspaceRoot $WorkspaceRoot -InstallRoot $InstallRoot -Explicit:$explicit -Remove
Set-MdrmInstallPython -RuntimeRoot $InstallRoot
$pinRun = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.pg_artifact") -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
if ($pinRun.ExitCode -ne 0 -or -not $pinRun.Text) { throw "PostgreSQL özeti okunamadı." }
$pinLines = @($pinRun.Text -split "`n")
if ($pinLines.Count -lt 3) { throw "PostgreSQL özeti okunamadı." }
$pin = $pinLines[0].Trim().ToLower()
$url = $pinLines[1].Trim()
$shaUrl = $pinLines[2].Trim()
if ($ArchiveSha256.Trim().ToLower() -ne $pin) { throw "Verilen SHA-256 sabit resmi özete eşit değil. Kurulum durdu." }
if ($PgPort -in 80, 443, 8000, 8800) { throw "Bu port PostgreSQL için kullanılamaz." }
if ((Get-MdrmListeningPorts) -contains $PgPort) { throw "PostgreSQL portu dolu. Mevcut süreç durdurulmaz." }

$incoming = Join-Path $InstallRoot "incoming"
$zip = Join-Path $incoming "postgresql-16.15-5-windows-x64-binaries.zip"
$pgsql = Join-Path $InstallRoot "pgsql"
$data = Join-Path $InstallRoot "pgdata"
$secrets = Join-Path $InstallRoot "secrets"
$unpack = Join-Path $InstallRoot "pgsql-unpack"

function Test-MdrmReparse([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    $item = Get-Item -LiteralPath $Path -Force
    return [bool]($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
}
$incomingExists = Test-Path -LiteralPath $incoming
$incomingDir = $false
if ($incomingExists) { $incomingDir = (Get-Item -LiteralPath $incoming -Force).PSIsContainer }
$zipExists = Test-Path -LiteralPath $zip
$zipHash = ""
if ($zipExists) { $zipHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLower() }
$entries = @()
if (Test-Path -LiteralPath $unpack) {
    $entries = @(Get-ChildItem -LiteralPath $unpack -Recurse -Force | ForEach-Object {
        $_.FullName.Substring((Resolve-Path -LiteralPath $unpack).Path.Length).TrimStart("\")
    })
}
$facts = @{
    incoming_exists = $incomingExists
    incoming_is_directory = $incomingDir
    incoming_reparse = (Test-MdrmReparse $incoming)
    zip_exists = $zipExists
    zip_sha256 = $zipHash
    official_sha256 = ""
    pgdata_exists = (Test-Path -LiteralPath $data)
    secrets_exists = (Test-Path -LiteralPath $secrets)
    pgsql_exists = (Test-Path -LiteralPath $pgsql)
    unpack_exists = (Test-Path -LiteralPath $unpack)
    unpack_entries = $entries
    allow_download = [bool]$AllowDownload
    archive_supplied = [bool]$ArchivePath
}
$plan = Invoke-MdrmPgPlan -Facts $facts
if (-not $plan.uygun) { throw $plan.mesaj }
if ($plan.create_incoming) { New-Item -ItemType Directory -Path $incoming | Out-Null }
if ($plan.fetch_official) {
    $vendor = Invoke-MdrmWeb -Uri $shaUrl
    $official = (([string]$vendor.Content) -split "\s+")[0].Trim().ToLower()
    $facts.official_sha256 = $official
    $plan = Invoke-MdrmPgPlan -Facts $facts
    if (-not $plan.uygun) { throw $plan.mesaj }
}
if ($plan.reuse_zip -and $plan.download_zip) { throw "Doğrulanmış arşiv varken indirme istendi. Durdu." }
if ($plan.download_zip) {
    if (Test-Path -LiteralPath $zip) { throw "Arşiv var. Üzerine indirilmedi." }
    $partial = "$zip.partial"
    Invoke-MdrmWeb -Uri $url -OutFile $partial
    $got = (Get-FileHash -Algorithm SHA256 -LiteralPath $partial).Hash.ToLower()
    if ($got -ne $pin) {
        throw "İndirilen arşiv özeti uyuşmuyor. Tamamlanmış dosyaya yazılmadı."
    }
    Move-Item -LiteralPath $partial -Destination $zip
}
if ($plan.copy_archive) {
    if (Test-Path -LiteralPath $zip) { throw "Arşiv var. Kopya ile değiştirilmedi." }
    $archiveFull = [IO.Path]::GetFullPath($ArchivePath)
    $rootFull = [IO.Path]::GetFullPath($WorkspaceRoot)
    if (-not $archiveFull.StartsWith($rootFull.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw "Arşiv seçilen çalışma alanının dışında."
    }
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $archiveFull).Hash.ToLower() -ne $pin) {
        throw "Kaynak arşivin özeti uyuşmuyor. Kopyalanmadı."
    }
    Copy-Item -LiteralPath $archiveFull -Destination $zip
}
if (-not $plan.extract) { throw "Arşiv açma kararı yok. Durdu." }
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $zip).Hash.ToLower() -ne $pin) {
    throw "Arşiv SHA-256 uyuşmuyor. Açılmadı."
}
if ($plan.remove_own_unpack) {
    if (Test-MdrmReparse $unpack) { throw "pgsql-unpack yeniden ayrıştırma noktası. Silinmedi." }
    Remove-Item -LiteralPath $unpack -Recurse -Force
}
if (Test-Path -LiteralPath $unpack) { throw "pgsql-unpack duruyor. Silinmedi." }
New-Item -ItemType Directory -Path $unpack | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead($zip)
try {
    foreach ($entry in $archive.Entries) {
        $name = $entry.FullName.Replace("/", "\")
        if ($name.StartsWith("\") -or $name.Contains("..")) { throw "Arşiv yolu güvenli değil." }
        $target = [IO.Path]::GetFullPath((Join-Path $unpack $name))
        if (-not $target.StartsWith([IO.Path]::GetFullPath($unpack).TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
            throw "Arşiv hedef kökün dışına çıkıyor."
        }
        if ($entry.FullName.EndsWith("/")) {
            New-Item -ItemType Directory -Force -Path $target | Out-Null
            continue
        }
        New-Item -ItemType Directory -Force -Path (Split-Path $target) | Out-Null
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $false)
    }
} finally { $archive.Dispose() }
$unpackedBin = Join-Path $unpack "pgsql"
if (-not (Test-Path (Join-Path $unpackedBin "bin\initdb.exe"))) { throw "Arşivde pgsql\bin\initdb.exe yok." }
if (-not $plan.initdb) { throw "Veritabanı başlatma kararı yok." }
if ((Test-Path -LiteralPath $pgsql) -or (Test-Path -LiteralPath $data) -or (Test-Path -LiteralPath $secrets)) {
    throw "pgsql, pgdata veya sır bu arada oluştu. Üzerine yazılmadı."
}
Move-Item -LiteralPath $unpackedBin -Destination $pgsql
Remove-Item -LiteralPath $unpack -Recurse -Force
New-Item -ItemType Directory -Path $secrets | Out-Null
Protect-MdrmDirectory -Path $secrets
function New-MdrmSecret {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([BitConverter]::ToString($bytes) -replace "-", "").ToLower()
}
$super = New-MdrmSecret
$owner = New-MdrmSecret
$app = New-MdrmSecret
$pwFile = Join-Path $secrets "bootstrap.pw"
Set-Content -LiteralPath $pwFile -Value $super -Encoding ascii -NoNewline
New-Item -ItemType Directory -Path $data | Out-Null
$initdb = Join-Path $pgsql "bin\initdb.exe"
$mdrmNative = Invoke-MdrmNative -FilePath $initdb -ArgumentList @("-D",$data,"--username=mdorm_bootstrap","--pwfile=$pwFile","--encoding=UTF8","--locale-provider=icu","--icu-locale=tr-TR","--auth=scram-sha-256")
if ($mdrmNative.ExitCode -ne 0) { throw "initdb başarısız. SQLite kullanılmadı." }
@"
listen_addresses = '127.0.0.1'
port = $PgPort
password_encryption = scram-sha-256
"@ | Add-Content -LiteralPath (Join-Path $data "postgresql.conf") -Encoding ascii
Set-Content -LiteralPath (Join-Path $data "pg_hba.conf") -Encoding ascii -Value @"
# MDORM proje içi. Yalnız geri döngü ve SCRAM.
host all all 127.0.0.1/32 scram-sha-256
"@
$log = Join-Path $InstallRoot "run"
New-Item -ItemType Directory -Path $log -Force | Out-Null
$pgLog = Join-Path $log "postgres.log"
$pgctl = Join-Path $pgsql "bin\pg_ctl.exe"
$basla = Invoke-MdrmServiceStart -FilePath $pgctl -ArgumentList @("-D",$data,"-l",$pgLog,"start")
if ($basla.ExitCode -ne 0) { throw "PostgreSQL başlatılamadı." }
Wait-MdrmPgReady -PgIsReady (Join-Path $pgsql "bin\pg_isready.exe") -Port $PgPort
Push-MdrmCallerEnv -Name "PGPASSWORD" -Value $super
try {
$psql = Join-Path $pgsql "bin\psql.exe"
$sql = Join-Path $secrets "bootstrap.sql"
@"
CREATE ROLE mdorm_owner LOGIN PASSWORD '$owner' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE mdorm_app LOGIN PASSWORD '$app' NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE mdorm_loader NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
GRANT mdorm_app TO mdorm_loader;
GRANT mdorm_loader TO mdorm_owner;
CREATE DATABASE mdorm_dev OWNER mdorm_owner TEMPLATE template0 LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR';
"@ | Set-Content -LiteralPath $sql -Encoding ascii
$mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$PgPort,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-f",$sql)
if ($mdrmNative.ExitCode -ne 0) { throw "Rol veya veritabanı oluşturulamadı." }
Remove-Item -LiteralPath $sql -Force
$ext = Join-Path $secrets "extensions.sql"
@"
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS unaccent;
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
REVOKE ALL ON DATABASE mdorm_dev FROM PUBLIC;
GRANT CONNECT, TEMP ON DATABASE mdorm_dev TO mdorm_owner;
GRANT CONNECT ON DATABASE mdorm_dev TO mdorm_app;
"@ | Set-Content -LiteralPath $ext -Encoding ascii
$mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$PgPort,"-U","mdorm_bootstrap","-d","mdorm_dev","-v","ON_ERROR_STOP=1","-f",$ext)
if ($mdrmNative.ExitCode -ne 0) { throw "Uzantılar kurulamadı." }
Remove-Item -LiteralPath $ext -Force
} finally {
    Restore-MdrmCallerEnv
}
$envFile = Join-Path $secrets "mdorm-dev.env"
@"
MDORM_ENV=DEV
MDORM_ALLOW_SYNTHETIC_OIDC=1
MDORM_HOST=127.0.0.1
PGHOST=127.0.0.1
PGPORT=$PgPort
MDORM_PG_SUPER_PASSWORD=$super
MDORM_DB_OWNER_PASSWORD=$owner
MDORM_DB_APP_PASSWORD=$app
MDORM_DATABASE_URL=postgresql+psycopg://mdorm_app:${app}@127.0.0.1:${PgPort}/mdorm_dev
MDORM_DATABASE_URL_OWNER=postgresql+psycopg://mdorm_owner:${owner}@127.0.0.1:${PgPort}/mdorm_dev
"@ | Set-Content -LiteralPath $envFile -Encoding ascii
Protect-MdrmPrivateFile -Path $envFile
if (Test-Path -LiteralPath $pwFile) { Protect-MdrmPrivateFile -Path $pwFile }
Write-Output "Taşınabilir PostgreSQL hazır. Sırlar yazdırılmadı. Hizmet ve PATH değişmedi. Göç için Goc-MDORM.ps1 çalıştırın."
