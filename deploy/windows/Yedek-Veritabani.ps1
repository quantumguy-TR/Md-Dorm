# Proje içi pg_dump. Sır yazdırılmaz. Çıktı yalnız kurulum kökünün backup klasörüne gider.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [Parameter(Mandatory = $true)][string]$Database,
    [string]$AnahtarDosyasi = "",
    [string]$YedekDosyasi = "",
    [string]$SonucDosyasi = "",
    [switch]$Dogrula
)
$ErrorActionPreference = "Stop"
$ConfirmPreference = "None"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
if ([string]::IsNullOrWhiteSpace($AnahtarDosyasi)) { throw "Anahtar dosyası açık verilmedi. Örtük yol seçilmedi. Yazılmadı." }
if ($Dogrula) {
    if (-not $YedekDosyasi -or -not (Test-Path -LiteralPath $YedekDosyasi)) { throw "Dogrulama yedek dosyasi ister. Duz metin yazilmadi." }
    $ham = Read-MdrmKeyBytes -Path $AnahtarDosyasi -Ham
    $yol = $YedekDosyasi.Replace('"', '')
    $arg = '-m mdorm.backupcrypto dogrula "' + $yol + '"'
    $sonucBayt = Invoke-MdrmByteProcess -Arguments $arg -Stdin $ham -TimeoutSec 30
    $metin = [Text.Encoding]::ASCII.GetString($sonucBayt).Trim()
    if ($metin -ne "ACILDI" -and $metin -ne "ACILMADI") { throw "Dogrulama sonucu yok. Duz metin yazilmadi." }
    Write-Output $metin
    if ($metin -eq "ACILDI") { exit 0 }
    exit 1
}
if ($Database -notmatch '^(mdorm_dev|mdorm_restore_[a-z0-9_]{1,24})$') { throw "Yedek adı canlı olmayan veya kopya adı değil. Alınmadı." }
$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$secretFile = [string]$split.secret_file
if (-not (Test-Path -LiteralPath $secretFile)) { throw "Sır dosyası PG kökünde yok. Yedek alınmadı." }
Invoke-MdrmPathGuard -Path ([string]$split.pgdata) -Root ([string]$split.pg_root)
$dumpBin = [string]$split.pg_dump
if (-not (Test-Path -LiteralPath $dumpBin)) { throw "Proje pg_dump yok. Yedek alınmadı. Göç başlamadı." }
if (-not (Test-MdrmAltYol -Child $dumpBin -Parent ([string]$split.pg_root))) {
    throw "pg_dump PG kökünün dışında. Yedek alınmadı."
}
$backupDir = [string]$split.backup_dir
Assert-MdrmUpgradeWrite -Path (Join-Path $backupDir "yer.txt") -Split $split
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$dump = Join-Path $backupDir ("db-" + (Get-Date -Format "yyyyMMddHHmmss") + ".dump")
$dumpFull = [IO.Path]::GetFullPath($dump)
if (-not (Test-MdrmAltYol -Child $dumpFull -Parent $backupDir)) {
    throw "Yedek yolu backup klasörünün dışında."
}
try {
    Import-MdrmSecretEnv -Path $secretFile -Only @("PGPORT", "MDORM_DB_OWNER_PASSWORD")
    $key = Read-MdrmKeyBytes -Path $AnahtarDosyasi
    Push-MdrmCallerEnv -Name "PGPASSWORD" -Value ([string]$env:MDORM_DB_OWNER_PASSWORD)
    $mdrmNative = Invoke-MdrmNative -FilePath $dumpBin -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_owner","-d",$Database,"-Fc","-f",$dumpFull)
    if ($mdrmNative.ExitCode -ne 0) { throw "pg_dump başarısız. Göç başlamadı." }
    if ($null -eq $key -or $key.Length -ne 32) {
        Remove-Item -LiteralPath $dumpFull -Force -ErrorAction SilentlyContinue
        throw "Yedek anahtarı yok. Düz yedek bırakılmadı."
    }
    Protect-MdrmBackupKey
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:MDORM_DB_OWNER_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:MDORM_PG_SUPER_PASSWORD -ErrorAction SilentlyContinue
    $python = Get-MdrmChosenPython
    $enc = $dumpFull + ".aes"
    Push-MdrmCallerEnv -Name "MDORM_BACKUP_IN" -Value $dumpFull
    Push-MdrmCallerEnv -Name "MDORM_BACKUP_OUT" -Value $enc
    $sifre = Invoke-MdrmKeyProcess -Executable $python -Arguments "-m mdorm.backupcrypto encrypt" -Key $key -TimeoutSec 120
    if ($sifre.ExitCode -ne 0) {
        Remove-Item -LiteralPath $dumpFull -Force -ErrorAction SilentlyContinue
        throw "Yedek şifrelenemedi. Düz dosya silindi."
    }
    Remove-Item -LiteralPath $dumpFull -Force
    Remove-Item Env:MDORM_BACKUP_IN -ErrorAction SilentlyContinue
    Remove-Item Env:MDORM_BACKUP_OUT -ErrorAction SilentlyContinue
    $sha256 = (Get-FileHash -LiteralPath $enc -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($SonucDosyasi) {
        $govde = @{ yol = $enc; sha256 = $sha256 } | ConvertTo-Json -Compress
        Write-MdrmAtomicText -Path $SonucDosyasi -Text ($govde + "`n")
    }
    $key = $null
} finally {
    $key = $null
    Restore-MdrmCallerEnv
}
Write-Output "Veritabanı yedeği alındı. Sır yazdırılmadı."
