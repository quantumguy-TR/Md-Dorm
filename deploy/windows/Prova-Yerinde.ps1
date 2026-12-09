# Taze yedeğin kopya provası. Klon göçü bu betiğin paketindeki Alembic ile koşar.
# -Tamamla tek başına prova yazamaz. Dosya yalnız klon hedef head'e varınca yazılır.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [Parameter(Mandatory = $true)][string]$BackupFile,
    [Parameter(Mandatory = $true)][string]$CopyName,
    [Parameter(Mandatory = $true)][string]$AnahtarDosyasi,
    [Parameter(Mandatory = $true)][string]$ProvaDosyasi,
    [switch]$Uygula,
    [switch]$Tamamla
)
$ErrorActionPreference = "Stop"
$ConfirmPreference = "None"
if ($Tamamla -and -not $Uygula) { throw "Tamamla kopya ve göç olmadan prova yazamaz." }
if (-not $Uygula) { throw "Prova -Uygula ister. Yazılmadı." }
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
if (-not (Test-Path -LiteralPath $BackupFile)) { throw "Yedek dosyası yok. Prova yazılmadı." }
$yedekBilgi = Get-Item -LiteralPath $BackupFile
$zamanRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import os,sys,datetime; st=os.stat(sys.argv[1]); print(datetime.datetime.fromtimestamp(st.st_mtime, datetime.timezone.utc).isoformat())",$BackupFile)
if ($zamanRaw.ExitCode -ne 0 -or -not $zamanRaw.Text) { throw "Yedek zamanı okunamadı. Prova yazılmadı." }
$yedekZamani = $zamanRaw.Text.Trim()
$yas = [DateTimeOffset]::UtcNow - [DateTimeOffset]::Parse($yedekZamani)
if ($yas -lt [TimeSpan]::Zero -or $yas -gt [TimeSpan]::FromHours(24)) { throw "Yedek son 24 saat içinde alınmış olmalıdır. Prova yazılmadı." }
$paketKok = Get-MdrmPackageRoot
& (Join-Path $PSScriptRoot "GeriYukle-Kopya.ps1") -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -BackupFile $BackupFile -CopyName $CopyName -AnahtarDosyasi $AnahtarDosyasi
if (-not $?) { throw "Kopya açılmadı. Prova yazılmadı." }
$sirOnce = Get-MdrmSirOzet -Kok $RuntimeRoot
$taslak = Join-Path ([IO.Path]::GetTempPath()) ("mdorm-prova-" + [guid]::NewGuid().ToString("N") + ".json")
try {
    & (Join-Path $PSScriptRoot "Goc-MDORM.ps1") -Mod klon -Database $CopyName -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -ProvaDosyasi $taslak -KodKoku $paketKok
    if (-not $?) { throw "Klon göçü olmadı. Prova yazılmadı." }
    $split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
    Import-MdrmSecretEnv -Path ([string]$split.secret_file) -Only @("PGPORT", "MDORM_DB_OWNER_PASSWORD")
    $headRaw = Invoke-MdrmNative -FilePath ([string]$split.psql) -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_owner","-d",$CopyName,"-At","-c","SELECT version_num FROM alembic_version") -ChildEnvironment @{ PGPASSWORD = [string]$env:MDORM_DB_OWNER_PASSWORD }
    if ($headRaw.ExitCode -ne 0 -or -not $headRaw.Text) { throw "Klon Alembic sürümü okunamadı. Prova yazılmadı." }
    $klon = $headRaw.Text.Trim()
    $sha = (Get-FileHash -LiteralPath $BackupFile -Algorithm SHA256).Hash.ToLowerInvariant()
    $envanter = @{ lokasyon_sayisi = 0; lokasyon_kodlari = @(); org_sayisi = 0; org_kodlari = @() }
    if (Test-Path -LiteralPath $taslak) {
        $yazilan = (Read-MdrmUtf8Text -Path $taslak) | ConvertFrom-Json
        if ($yazilan.bos_kapsam) { $envanter = $yazilan.bos_kapsam }
    }
    $sirAra = Get-MdrmSirOzet -Kok $RuntimeRoot
    if ($sirAra -ne $sirOnce) {
        if (Test-Path -LiteralPath $ProvaDosyasi) { Remove-Item -LiteralPath $ProvaDosyasi -Force -ErrorAction SilentlyContinue }
        throw "KALDI. Canli sir dizini prova sirasinda degisti. Prova dosyasi yazilmadi. Cikis 1."
    }
    $facts = @{
        yol = [IO.Path]::GetFullPath($ProvaDosyasi)
        yedek_sha256 = $sha
        yedek_adi = $yedekBilgi.Name
        yedek_zamani = $yedekZamani
        veritabani = $CopyName
        klon_alembic = $klon
        bos_kapsam = $envanter
        now = [DateTimeOffset]::UtcNow.ToString("o")
    } | ConvertTo-Json -Compress -Depth 6
    $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.yerinde","prova-kaydet") -StdinText $facts -ChildEnvironment @{ PYTHONPATH = $paketKok }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Prova dosyası yazılmadı." }
    $yazildi = $raw.Text | ConvertFrom-Json
    if (-not $yazildi.uygun) { throw $yazildi.mesaj }
    Write-Output ("Prova yazildi. Alembic " + [string]$yazildi.alembic)
} finally {
    if ($taslak -and (Test-Path -LiteralPath $taslak)) { Remove-Item -LiteralPath $taslak -Force -ErrorAction SilentlyContinue }
    $sirSonra = Get-MdrmSirOzet -Kok $RuntimeRoot
    if ($sirSonra -ne $sirOnce) {
        if (Test-Path -LiteralPath $ProvaDosyasi) { Remove-Item -LiteralPath $ProvaDosyasi -Force -ErrorAction SilentlyContinue }
        Write-Output "KALDI. Canli sir dizini prova sirasinda degisti. SHA veya yazilma zamani ayni degil. Prova dosyasi gecersiz. Cikis 1."
        exit 1
    }
    Restore-MdrmCallerEnv
}
