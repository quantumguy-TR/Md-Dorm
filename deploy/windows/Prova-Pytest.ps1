# Windows prova pytest. Makine PATH, hizmet, kayit ve guvenlik duvari degismez.
# Yedi laboratuvar testi initdb.exe ister. Bu betik yalniz surec ortamini yazar.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InstallRoot,
    [string]$PgRoot,
    [switch]$Calistir
)
$ErrorActionPreference = "Stop"
$root = [IO.Path]::GetFullPath($InstallRoot).TrimEnd("\")
if ($PSBoundParameters.ContainsKey("PgRoot") -and $PgRoot) {
    $pg = [IO.Path]::GetFullPath($PgRoot).TrimEnd("\")
    $initdb = Join-Path $pg "pgsql\bin\initdb.exe"
    if (-not (Test-Path -LiteralPath $initdb)) { throw "pgsql\bin\initdb.exe yok. PGBIN yazilmadi. Test baslamadi." }
} else {
    $initdb = Join-Path $root "pgsql\bin\initdb.exe"
    $pg = $root
}
$pgKok = ""
$pgBin = ""
if (Test-Path -LiteralPath $initdb) {
    $pgBin = Split-Path -LiteralPath $initdb
    $pgKok = $pg
    Write-Output ("PGBIN=" + $pgBin)
    Write-Output ("MDORM_PG_ROOT=" + $pgKok)
} else {
    Write-Output "PGBIN ve MDORM_PG_ROOT yok. pgsql\bin\initdb.exe bulunamadi. Yedi laboratuvar testi atlanir. Atlama gecti sayilmaz."
}
if (-not $Calistir) { return }
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) { throw "Kurulum .venv python.exe yok. Global py kullanılmadı." }
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$secret = Join-Path $root "secrets\mdorm-dev.env"
if (-not (Test-Path -LiteralPath $secret)) { throw "Sır dosyası yok. Test veritabanı açılmadı. Sahte sır yazılmadı." }
$super = $null
$pgPort = $null
Get-Content -LiteralPath $secret | ForEach-Object {
    if ($_ -match "^MDORM_PG_SUPER_PASSWORD=(.*)$") { $super = $Matches[1] }
    elseif ($_ -match "^PGPORT=(.*)$") { $pgPort = $Matches[1] }
}
if (-not $super -or -not $pgPort) { throw "Test veritabanı için port veya bootstrap sırı yok. Değer yazdırılmadı." }
$pgMetin = ([string]$pgPort).Trim()
if ($pgMetin -eq "55432" -or $pgMetin -match '(^|[^0-9])55432([^0-9]|$)') {
    $super = $null
    throw "55432 canlı PostgreSQL portudur. Prova bağlanmadı."
}
$psql = Join-Path $pgBin "psql.exe"
if (-not (Test-Path -LiteralPath $psql)) { throw "pgsql\bin\psql.exe yok. Test veritabanı açılmadı." }
$sifre = @{ PGPASSWORD = [string]$super }
$var = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$pgPort,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-At","-c","SELECT 1 FROM pg_database WHERE datname = 'mdorm_test'") -ChildEnvironment $sifre
if ($var.ExitCode -ne 0) { $super = $null; throw "Test veritabanı okunamadı. pytest baslamadi." }
if ($var.Text.Trim() -ne "1") {
    $ac = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$pgPort,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-c","CREATE DATABASE mdorm_test OWNER mdorm_owner TEMPLATE template0 LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'") -ChildEnvironment $sifre
    if ($ac.ExitCode -ne 0) { $super = $null; throw "mdorm_test acilamadi. pytest baslamadi." }
    $extSql = Join-Path $PSScriptRoot "..\sql\01_extensions.sql"
    $ext = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$pgPort,"-U","mdorm_bootstrap","-d","mdorm_test","-v","ON_ERROR_STOP=1","-f",$extSql) -ChildEnvironment $sifre
    if ($ext.ExitCode -ne 0) { $super = $null; throw "mdorm_test uzantisi acilmadi. pytest baslamadi." }
}
$super = $null
$cocuk = @{ MDORM_INSTALL_ROOT = $root; PYTHONPATH = $root; PYTHONNOUSERSITE = "1" }
if ($pgKok) { $cocuk["MDORM_PG_ROOT"] = $pgKok }
if ($pgBin) { $cocuk["PGBIN"] = $pgBin }
$mdrmNative = Invoke-MdrmNative -FilePath $python -ArgumentList @("-s","-m","pytest","tests","-q","--tb=line") -WorkingDirectory $root -TimeoutSec 7200 -ChildEnvironment $cocuk
if ($mdrmNative.Text) { Write-Output $mdrmNative.Text }
Write-Output ("Pytest cikis: " + $mdrmNative.ExitCode)
exit $mdrmNative.ExitCode
