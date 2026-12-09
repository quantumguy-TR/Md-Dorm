# Canlı kurulumun yerinde yükseltmesi. Sır yeniden üretilmez ve kopyalanmaz.
# -YerindeYukselt ve sabit onay metni olmadan yazılmaz.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [Parameter(Mandatory = $true)][string]$WorkspaceRoot,
    [Parameter(Mandatory = $true)][string]$StagingRoot,
    [Parameter(Mandatory = $true)][string]$BackupFile,
    [Parameter(Mandatory = $true)][string]$ProvaDosyasi,
    [Parameter(Mandatory = $true)][string]$OnayMetni,
    [switch]$YerindeYukselt,
    [switch]$Plan,
    [switch]$IzoleProva,
    [string]$AnahtarDosyasi = "",
    [ValidateRange(1, 7200)][int]$ZamanAsimiSaniye = 600,
    [ValidateRange(1, 7200)][int]$SaglikZamanAsimiSaniye = 120
)
$ErrorActionPreference = "Stop"
$ConfirmPreference = "None"
if (-not $YerindeYukselt) { throw "Yerinde yükseltme -YerindeYukselt ister. Yazılmadı." }
if ([string]::IsNullOrWhiteSpace($AnahtarDosyasi)) { throw "Anahtar dosyası açık verilmedi. Örtük yol seçilmedi. Yazılmadı." }
$anahtarYol = [IO.Path]::GetFullPath($AnahtarDosyasi)
if (-not (Test-Path -LiteralPath $anahtarYol)) { throw "Anahtar dosyası yok. Örtük yol seçilmedi. Yazılmadı." }
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$manifestPath = [string]$split.manifest
if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Kurulum manifestosu yok. Yerinde yükseltme yazılmadı." }
$manifest = (Read-MdrmUtf8Text -Path $manifestPath) | ConvertFrom-Json
if ($manifest.urun -ne "mdorm") { throw "Manifest MDORM kaydı değil. Yerinde yükseltme yazılmadı." }
$oncekiSurum = [string]$manifest.surum
if (-not $oncekiSurum) { $oncekiSurum = "0.1.3.dev0" }
$secretFile = [string]$split.secret_file
if (-not (Test-Path -LiteralPath $secretFile)) { throw "Sır dosyası yok. Yerinde yükseltme yazılmadı." }
if (-not $Plan -and -not (Test-MdrmYukseltSirlari -Path $secretFile)) {
    Write-Output "KALDI. Sır dosyasında MDORM_DB_APP_PASSWORD, MDORM_DB_OWNER_PASSWORD, MDORM_PG_SUPER_PASSWORD, MDORM_DATABASE_URL_OWNER veya PGPORT yok. Yükseltme başlamadı. Veritabanına dokunulmadı."
    exit 1
}
$envDb = ""
$pgPort = $null
Get-Content -LiteralPath $secretFile | ForEach-Object {
    if ($_ -match '^MDORM_DATABASE_URL=.*/([^/?]+)\s*$') { $envDb = $Matches[1] }
    if ($_ -match '^PGPORT=(\d+)\s*$') { $pgPort = [int]$Matches[1] }
}
$sha = (Get-FileHash -LiteralPath $BackupFile -Algorithm SHA256).Hash.ToLowerInvariant()
$paketSurumHam = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.overlay","package-version") -ChildEnvironment @{ PYTHONPATH = [IO.Path]::GetFullPath($StagingRoot) } -WorkingDirectory ([IO.Path]::GetFullPath($StagingRoot))
if ($paketSurumHam.ExitCode -ne 0 -or -not $paketSurumHam.Text) { throw "Paket sürümü okunamadı. Yükseltme yazılmadı." }
$paketShaDosya = Join-Path ([IO.Path]::GetFullPath($StagingRoot)) ("deploy\windows\overlay-" + $paketSurumHam.Text.Trim() + ".sha256")
if (-not (Test-Path -LiteralPath $paketShaDosya)) { throw "Paket özeti yok. Yükseltme yazılmadı." }
$paketSha = (Get-FileHash -LiteralPath $paketShaDosya -Algorithm SHA256).Hash.ToLowerInvariant()
$provaReader = New-Object System.IO.StreamReader($ProvaDosyasi, $true)
try { $prova = $provaReader.ReadToEnd() | ConvertFrom-Json } finally { [void]$provaReader.Close() }
$now = [DateTimeOffset]::UtcNow.ToString("o")
$facts = @{
    onay_metni = $OnayMetni
    runtime_root = [string]$split.runtime_root
    env_database = $envDb
    yedek_yol = [IO.Path]::GetFullPath($BackupFile)
    yedek_sha256 = $sha
    paket_sha256 = $paketSha
    now = $now
    manifest = $manifest
    prova = $prova
    canli = (-not [bool]$IzoleProva)
    pg_port = $pgPort
} | ConvertTo-Json -Compress -Depth 6
$planRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.yerinde import plan_yerinde_upgrade; from mdorm.machine_io import read_json_stdin, write_json; write_json(plan_yerinde_upgrade(read_json_stdin()))") -StdinText $facts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "Yerinde plan kapandı. Yazılmadı." }
$yukseltKarari = $planRaw.Text | ConvertFrom-Json
if (-not $yukseltKarari.uygun) { throw $yukseltKarari.mesaj }
$yukseltCikis = $null
try {
Push-MdrmCallerEnv -Name "PYTHONPATH" -Value (Get-MdrmPackageRoot)
$portFacts = @{ manifest = $manifest; canli = (-not [bool]$IzoleProva); pg_port = $pgPort }
$portRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.yerinde import uygulama_portu; from mdorm.machine_io import read_json_stdin, write_json; raw=read_json_stdin(); write_json(uygulama_portu(raw.get('manifest'), canli=bool(raw.get('canli')), pg_port=raw.get('pg_port')))") -StdinText ($portFacts | ConvertTo-Json -Compress -Depth 6) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
if ($portRaw.ExitCode -ne 0 -or -not $portRaw.Text) { throw "Uygulama portu okunamadı. Yazılmadı." }
$portKarar = $portRaw.Text | ConvertFrom-Json
if (-not $portKarar.uygun) { throw $portKarar.mesaj }
$hedefPort = [int]$portKarar.port
if ($portKarar.kayit -eq $true) { Write-Output "Canlı manifesto portu yok. 8741 bir kez açıkça kaydedilir." }
if ($Plan) {
    Write-Output ("Yerinde plan. Adimlar: " + ($yukseltKarari.adimlar -join ", "))
    Write-Output $yukseltKarari.port_notu
    Write-Output ("Port: " + $hedefPort)
    Write-Output "Yazilmadi."
    $yukseltCikis = 0
}
if ($null -eq $yukseltCikis) {
Import-MdrmSecretEnv -Path $secretFile -Only @("MDORM_DATABASE_URL_OWNER")
$sahte = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.saglik_geri") -TimeoutSec 30 -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot); MDORM_DATABASE_URL_OWNER = [string]$env:MDORM_DATABASE_URL_OWNER }
if (-not $sahte.Text) {
    Write-Output "KALDI. Sahte saglik denetimi kapandi. Yukseltme baslamadi. Veritabanina dokunulmadi."
    exit 1
}
$sahteRapor = $sahte.Text | ConvertFrom-Json
if ($sahte.ExitCode -ne 0 -or -not $sahteRapor.uygun) {
    Write-Output ("KALDI. " + [string]$sahteRapor.mesaj)
    Write-Output ("Kullanici satiri: " + [string]$sahteRapor.kullanici + ". Oturum satiri: " + [string]$sahteRapor.oturum + ".")
    foreach ($satir in @($sahteRapor.rapor)) {
        Write-Output ("Denetim sira=" + [string]$satir.sira + " eylem=" + [string]$satir.eylem + " nesne=" + [string]$satir.nesne)
    }
    exit 1
}
$dongu = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import os; from mdorm.acl import acl_anlik, dongu_metni; print(dongu_metni(acl_anlik(os.environ['MDORM_DATABASE_URL_OWNER'], 'mdorm_dev')))") -TimeoutSec 30 -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot); MDORM_DATABASE_URL_OWNER = [string]$env:MDORM_DATABASE_URL_OWNER }
if ($dongu.ExitCode -ne 0) { throw "Yetki dongusu okunamadi. Yukseltme baslamadi." }
if ($dongu.Text.Trim()) {
    Write-Output ("KALDI. " + $dongu.Text.Trim())
    exit 1
}
Sync-MdrmKaplamaKok -RuntimeRoot ([string]$split.runtime_root)
$yedekBetik = Join-Path $PSScriptRoot "Yedek-Veritabani.ps1"
$sonucDosya = Join-Path ([string]$split.backup_dir) ("yedek-" + [guid]::NewGuid().ToString("N") + ".json")
& $yedekBetik -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -Database mdorm_dev -AnahtarDosyasi $anahtarYol -SonucDosyasi $sonucDosya
if (-not (Test-Path -LiteralPath $sonucDosya)) { throw "Yeni yedek alınamadı. Dizin taranmadı. Yükseltme başlamadı." }
$yedekSonuc = (Read-MdrmUtf8Text -Path $sonucDosya) | ConvertFrom-Json
$yeniYol = [string]$yedekSonuc.yol
$yeniSha = ([string]$yedekSonuc.sha256).Trim().ToLowerInvariant()
if (-not $yeniYol -or $yeniSha.Length -ne 64) { throw "Yedek sonucu eksik. Dizin taranmadı. Yükseltme başlamadı." }
$hesap = (Get-FileHash -LiteralPath $yeniYol -Algorithm SHA256).Hash.ToLowerInvariant()
if ($hesap -ne $yeniSha) {
    Write-Output "KALDI. Yedek SHA uyuşmuyor. Yükseltme başlamadı."
    $yukseltCikis = 1
}
}
if ($null -eq $yukseltCikis) {
$dogrula = & $yedekBetik -Dogrula -YedekDosyasi $yeniYol -AnahtarDosyasi $anahtarYol -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -Database mdorm_dev
if (([string]$dogrula).Trim() -ne "ACILDI") { throw "Yeni yedek ACILDI değil. Yükseltme başlamadı." }
$BackupFile = $yeniYol
$yedekKayit = Join-Path ([string]$split.backup_dir) "yerinde-onceki-yedek.json"
New-Item -ItemType Directory -Force -Path ([string]$split.backup_dir) | Out-Null
Write-MdrmAtomicText -Path $yedekKayit -Text ((@{ yol = $yeniYol; sha256 = $yeniSha } | ConvertTo-Json -Compress) + "`n")
$envanter = $yukseltKarari.bos_kapsam
$lokKod = @($envanter.lokasyon_kodlari) -join ","
$orgKod = @($envanter.org_kodlari) -join ","
Write-Output ("Bos kapsam lokasyon {0}: {1}" -f $envanter.lokasyon_sayisi, $lokKod)
Write-Output ("Bos kapsam org {0}: {1}" -f $envanter.org_sayisi, $orgKod)
Write-MdrmProvaEnvanter -Path $ProvaDosyasi -LokasyonSayisi ([int]$envanter.lokasyon_sayisi) -LokasyonKodlari $lokKod -OrgSayisi ([int]$envanter.org_sayisi) -OrgKodlari $orgKod -PythonExe (Get-MdrmChosenPython)
$onceki = Join-Path ([string]$split.backup_dir) "yerinde-onceki-manifest.json"
New-Item -ItemType Directory -Force -Path ([string]$split.backup_dir) | Out-Null
Copy-Item -LiteralPath $manifestPath -Destination $onceki -Force
$eskiGrant = Join-Path ([string]$split.runtime_root) "deploy\sql\02_grant_app.sql"
$grantYedek = Join-Path ([string]$split.backup_dir) "yerinde-onceki-grant.sql"
if (Test-Path -LiteralPath $eskiGrant) { Copy-Item -LiteralPath $eskiGrant -Destination $grantYedek -Force }
$aclDosya = Join-Path ([string]$split.backup_dir) "yerinde-onceki-acl.json"
Import-MdrmSecretEnv -Path $secretFile -Only @("MDORM_DATABASE_URL_OWNER")
$aclRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import os; from mdorm.acl import acl_anlik; from mdorm.machine_io import read_json_stdin, write_json; write_json(acl_anlik(os.environ['MDORM_DATABASE_URL_OWNER'], 'mdorm_dev'))") -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot); MDORM_DATABASE_URL_OWNER = [string]$env:MDORM_DATABASE_URL_OWNER }
if ($aclRaw.ExitCode -ne 0 -or -not $aclRaw.Text) { throw "Canlı ACL anlık görüntüsü alınamadı. Göç başlamadı." }
[void][IO.File]::WriteAllText($aclDosya, $aclRaw.Text)
$faz = "hazir"
try {
    & (Join-Path $PSScriptRoot "Durdur-MDORM.ps1") -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -YerindePaket
    $faz = "port"
    if ((Get-MdrmListeningPorts) -contains $hedefPort) { throw "Port $hedefPort resmi durdurmadan sonra dolu. Surum $oncekiSurum ayakta kaldi. Yabancı süreç sonlandırılmadı. Çıkış 1." }
    $faz = "onkontrol"
    & (Join-Path $PSScriptRoot "Onkontrol-Venv.ps1") -RuntimeRoot $RuntimeRoot -StagingRoot $StagingRoot
    $faz = "kaplama"
    & (Join-Path $PSScriptRoot "Guncelle-MDORM.ps1") -WorkspaceRoot $WorkspaceRoot -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -StagingRoot $StagingRoot
    $surumRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.overlay","package-version") -ChildEnvironment @{ PYTHONPATH = [IO.Path]::GetFullPath($StagingRoot) } -WorkingDirectory ([IO.Path]::GetFullPath($StagingRoot))
    if ($surumRaw.ExitCode -ne 0 -or -not $surumRaw.Text) { throw "Paket sürümü okunamadı. Göç başlamadı." }
    $beklenenYeni = $surumRaw.Text.Trim()
    $faz = "goc"
    & (Join-Path $PSScriptRoot "Goc-MDORM.ps1") -Mod yerinde -Database "mdorm_dev" -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -OnayYerinde -OnayMetni $OnayMetni -ProvaDosyasi $ProvaDosyasi -YedekSha256 $sha -Now $now
    $updated = @{ } 
    $manifest.PSObject.Properties | ForEach-Object { $updated[$_.Name] = $_.Value }
    $updated.surum = $beklenenYeni
    $updated.veritabani = "mdorm_dev"
    $updated.port = $hedefPort
    $updated.yerinde_yukseltme = $true
    $updated.yerinde_onay = $OnayMetni
    $updated.yerinde_prova_sha = $sha
    Write-MdrmAtomicText -Path $manifestPath -Text (($updated | ConvertTo-Json -Depth 6) + "`n")
    $faz = "baslat"
    & (Join-Path $PSScriptRoot "Baslat-MDORM.ps1") -Port $hedefPort -Database "mdorm_dev" -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
    $faz = "saglik"
    $scheme = "http"
    $sertifikaYol = ""
    if ($updated.ContainsKey("ag") -and $null -ne $updated["ag"] -and $updated["ag"].acik -eq $true -and $updated["ag"].https -eq $true) {
        $scheme = "https"
        $sertifikaYol = [string]$updated["ag"].sertifika
    }
    $saglikAdres = "127.0.0.1"
    if ($updated.ContainsKey("ag") -and $null -ne $updated["ag"] -and [string]$updated["ag"].dinleme) {
        $saglikAdres = [string]$updated["ag"].dinleme
    }
    try {
        $yerelBilet = ""
        $yerelDosya = Join-Path ([string]$split.runtime_root) "sir\saglik.bilet"
        if (Test-Path -LiteralPath $yerelDosya) { $yerelBilet = ([IO.File]::ReadAllText($yerelDosya)).Trim() }
        Invoke-MdrmYukseltSaglik -Scheme $scheme -SertifikaYol $sertifikaYol -Adres $saglikAdres -Port $hedefPort -BeklenenSurum $beklenenYeni -ZamanAsimiSaniye $SaglikZamanAsimiSaniye -PidDosya (Join-Path ([string]$split.runtime_root) "run\app.pid") -YerelBilet $yerelBilet
    } catch {
        $saglikHata = [string]$_.Exception.Message
        if ($saglikHata -like "API süreci yok*") { throw "API süreci yok. Sağlık beklenmedi." }
        if ($saglikHata -like "Sağlık kontrolü zaman aşımına düştü*") { throw ("Sağlık kontrolü zaman aşımına düştü. Beklenen sürüm: " + $beklenenYeni) }
        throw
    }
} catch {
    $hata = $_.Exception.Message
    if ($faz -eq "kaplama") {
        $simdiRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.overlay","installed-version","--root",([string]$split.runtime_root)) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
        if ($simdiRaw.ExitCode -eq 0 -and $simdiRaw.Text.Trim() -eq $oncekiSurum) {
            $faz = "onkontrol"
            Write-Output "Kaplama denetimi dustu. Dosya degismedi. Veritabani degismedi."
        }
    }
    $portDolu = (Get-MdrmListeningPorts) -contains $hedefPort
    $geriSonuc = ""
    Push-MdrmCallerEnv -Name "PYTHONPATH" -Value (Get-MdrmPackageRoot)
    $onFacts = @{ faz = $faz; port_dolu = [bool]$portDolu; geri_sonuc = "" } | ConvertTo-Json -Compress
    $onRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.yerinde import karar_yukselt_hata; from mdorm.machine_io import read_json_stdin, write_json; raw=read_json_stdin(); write_json(karar_yukselt_hata(raw['faz'], raw['port_dolu'], raw.get('geri_sonuc') or ''))") -StdinText $onFacts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($onRaw.ExitCode -ne 0 -or -not $onRaw.Text) { throw "Yükseltme fazı okunamadı. Geri alma çalıştırılmadı." }
    $onKarar = $onRaw.Text | ConvertFrom-Json
    if ($onKarar.geri_al) {
        $geriSonuc = "HATA"
        $hesapGeri = ""
        if (Test-Path -LiteralPath $BackupFile) {
            $hesapGeri = (Get-FileHash -LiteralPath $BackupFile -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($hesapGeri -ne $yeniSha) {
            $geriSonuc = "KALDI"
            Write-Output "KALDI. Yedek SHA uyuşmuyor. Geri alma başlatılmadı."
        } else {
            try {
                $geriOut = & (Join-Path $PSScriptRoot "GeriAl-Yerinde.ps1") -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -WorkspaceRoot $WorkspaceRoot -BackupFile $BackupFile -OncekiManifest $onceki -OnayMetni $OnayMetni -YerindeGeriAl -AnahtarDosyasi $anahtarYol -YedekSha256 $yeniSha -AclDosya $aclDosya -ZamanAsimiSaniye $ZamanAsimiSaniye
                $geriMetin = @($geriOut) -join "`n"
                $geriSonuc = Resolve-MdrmGeriKarar -Metin $geriMetin
                $goster = @($geriMetin -split "`n" | Where-Object { $_.Trim() -ne "Geri alma ESIT" }) -join "`n"
                if ($goster.Trim()) { Write-Output $goster.TrimEnd() }
            } catch {
                $geriMetin = [string]$_.Exception.Message
                if ($geriMetin) { Write-Output ("Geri alma istisnasi: " + $geriMetin) }
                if ($geriMetin.StartsWith("KALDI")) { $geriSonuc = "KALDI" } else { $geriSonuc = "HATA" }
            }
        }
    }
    $sonFacts = @{ faz = $faz; port_dolu = [bool]$portDolu; geri_sonuc = $geriSonuc } | ConvertTo-Json -Compress
    $sonRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.yerinde import karar_yukselt_hata; from mdorm.machine_io import read_json_stdin, write_json; raw=read_json_stdin(); write_json(karar_yukselt_hata(raw['faz'], raw['port_dolu'], raw.get('geri_sonuc') or ''))") -StdinText $sonFacts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($sonRaw.ExitCode -ne 0 -or -not $sonRaw.Text) { throw "Yükseltme fazı okunamadı. Süreç başlatılmadı." }
    $karar = $sonRaw.Text | ConvertFrom-Json
    if (-not $karar.geri_al -and $faz -in @("kaplama", "goc", "baslat", "saglik")) { throw "Geri alma fazı karıştı. Yazılmadı." }
    if ($hata) { Write-Output $hata }
    if ($karar.baslat) {
        $basladi = $false
        $beklenenSurum = $oncekiSurum
        if ($geriSonuc -eq "ESIT") {
            $grantKurulum = Join-Path ([string]$split.backup_dir) "yerinde-onceki-grant.sql"
            if (-not (Test-Path -LiteralPath $grantKurulum)) { $grantKurulum = Join-Path ([string]$split.runtime_root) "deploy\sql\02_grant_app.sql" }
            if (Test-Path -LiteralPath $grantKurulum) {
                Import-MdrmSecretEnv -Path $secretFile -Only @("MDORM_DATABASE_URL_OWNER", "MDORM_DB_OWNER_PASSWORD", "MDORM_DB_APP_PASSWORD", "MDORM_PG_SUPER_PASSWORD", "PGPORT")
                if (-not $env:MDORM_DATABASE_URL_OWNER) {
                    Write-Output "KALDI. Sahip baglantisi yok. Eski yetki dosyasi semaya indirilmedi. Eski surum baslatilmadi."
                    exit 3
                }
                $geriYetki = Join-Path ([string]$split.backup_dir) "yerinde-geri-yetki.sql"
                try {
                    Invoke-MdrmGeriYetki -GrantSql $grantKurulum -WorkFile $geriYetki -Psql ([string]$split.psql) -Port ([int]$env:PGPORT) -Database "mdorm_dev" -AclDosya $aclDosya
                } catch {
                    Write-Output ("KALDI. Eski yetki dosyasi semaya uygulanamadi. Eski surum baslatilmadi. " + [string]$_.Exception.Message)
                    exit 3
                }
            }
        }
        Clear-MdrmProvaOrtami
        try {
            if ($hedefPort -eq 8741) {
                & (Join-Path $PSScriptRoot "Baslat-MDORM.ps1") -Port 8741 -Database "mdorm_dev" -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -OncekiCanli
                $basladi = $true
            } else {
                $geriManifest = $null
                if (Test-Path -LiteralPath $manifestPath) {
                    $geriManifest = Read-MdrmUtf8Text -Path $manifestPath | ConvertFrom-Json
                }
                $izinli = $null -ne $geriManifest -and $geriManifest.yerinde_yukseltme -eq $true -and [int]$geriManifest.port -eq $hedefPort -and [string]$geriManifest.veritabani -eq "mdorm_dev" -and [string]$geriManifest.yerinde_onay -eq $OnayMetni
                if (-not $izinli) {
                    Write-Output "KALDI. Izole port yerinde bayragi olmadan baslatilmadi. Eski surum ayaga kalkmadi."
                    exit 3
                }
                if ($geriManifest.surum) { $beklenenSurum = [string]$geriManifest.surum }
                & (Join-Path $PSScriptRoot "Baslat-MDORM.ps1") -Port $hedefPort -Database "mdorm_dev" -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
                $basladi = $true
            }
        } catch {
            Write-Output ("KALDI. Geri alinan surum baslamadi. " + [string]$_.Exception.Message)
            exit 3
        }
        if ($basladi) {
            $geriScheme = "http"
            $geriAdres = "127.0.0.1"
            $geriSertifika = ""
            if (Test-Path -LiteralPath $onceki) {
                $oncekiGovde = (Read-MdrmUtf8Text -Path $onceki) | ConvertFrom-Json
                if ($null -ne $oncekiGovde.ag -and $oncekiGovde.ag.https -eq $true) {
                    $geriScheme = "https"
                    if ($oncekiGovde.ag.dinleme) { $geriAdres = [string]$oncekiGovde.ag.dinleme }
                    $geriSertifika = [string]$oncekiGovde.ag.sertifika
                } elseif ($null -ne $oncekiGovde.ag -and $oncekiGovde.ag.dinleme) {
                    $geriAdres = [string]$oncekiGovde.ag.dinleme
                }
            }
            $saglikTamam = $false
            try {
                $pidDosya = Join-Path ([string]$split.runtime_root) "run\app.pid"
                $yerelBilet = ""
                $yerelDosya = Join-Path ([string]$split.runtime_root) "sir\saglik.bilet"
                if (Test-Path -LiteralPath $yerelDosya) { $yerelBilet = ([IO.File]::ReadAllText($yerelDosya)).Trim() }
                Invoke-MdrmYukseltSaglik -Scheme $geriScheme -SertifikaYol $geriSertifika -Adres $geriAdres -Port $hedefPort -BeklenenSurum $beklenenSurum -ZamanAsimiSaniye 30 -PidDosya $pidDosya -YerelBilet $yerelBilet -HazirYeter
                $apiPid = 0
                if (Test-Path -LiteralPath $pidDosya) {
                    try { $apiPid = [int](Get-Content -LiteralPath $pidDosya | Select-Object -First 1) } catch { $apiPid = 0 }
                }
                $saglikSurum = ""
                $saglikDurum = ""
                if ($null -ne $script:MdrmSonSaglikGovde) {
                    $saglikSurum = [string]$script:MdrmSonSaglikGovde.surum
                    $saglikDurum = [string]$script:MdrmSonSaglikGovde.durum
                }
                if ($env:OS -eq "Windows_NT") {
                    $kimlik = Test-MdrmWindowsKimlik -Kok ([string]$split.runtime_root) -Port $hedefPort -Dinleme $geriAdres -BaslaticiPid $apiPid -Surum $beklenenSurum -SaglikSurum $saglikSurum -SaglikDurum $saglikDurum -PidDosya $pidDosya
                } else {
                    $kimlikGirdi = @{ pid = $apiPid; kok = [string]$split.runtime_root; port = $hedefPort; surum = $beklenenSurum; saglik_surum = $saglikSurum; saglik_durum = $saglikDurum } | ConvertTo-Json -Compress
                    $kimlikRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.eski_kimlik") -StdinText $kimlikGirdi -TimeoutSec 20 -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
                    if ($kimlikRaw.ExitCode -ne 0 -or -not $kimlikRaw.Text) { throw "Eski surec kimligi tutmadi." }
                    $kimlik = $kimlikRaw.Text | ConvertFrom-Json
                }
                if (-not $kimlik.uygun) { throw ("Eski surec kimligi tutmadi. " + (($kimlik.neden -join ","))) }
                $oncekiSha = (Get-FileHash -LiteralPath $onceki -Algorithm SHA256).Hash.ToLowerInvariant()
                $simdiSha = (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLowerInvariant()
                if ($oncekiSha -ne $simdiSha) { throw "Manifest ozeti eski kayitla ayni degil." }
                $saglikTamam = $true
            } catch { }
            if (-not $saglikTamam) {
                Write-Output ("KALDI. Geri alinan surum ayaga kalkmadi. Kimliksiz saglik hazir donmedi veya surec eski agaca ait degil: " + $beklenenSurum)
                exit 3
            }
            if ($env:MDORM_DATABASE_URL_OWNER) {
                $yetki = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import os,sys; from mdorm.grants import app_select_uygun; sys.exit(0 if app_select_uygun(os.environ['MDORM_DATABASE_URL_OWNER'], 'mdorm_dev') else 1)") -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot); MDORM_DATABASE_URL_OWNER = [string]$env:MDORM_DATABASE_URL_OWNER }
                if ($yetki.ExitCode -ne 0) {
                    Write-Output "KALDI. Geri alinan surumde uygulama rolu katalog veya parti tablosunu okuyamiyor. 02_grant_app.sql yeniden uygulanmali. 0.1.100 semasinda da bu paket yetki dosyasi daraltilarak uygulanir."
                    exit 3
                }
            }
            Write-Output "Geri alma ESIT"
            exit 2
        }
    }
    if ($karar.kurtar) {
        Write-Output $karar.mesaj
        Write-Output ("& `"" + (Join-Path $PSScriptRoot "GeriAl-Yerinde.ps1") + "`" -Kurtar -RuntimeRoot `"" + $RuntimeRoot + "`" -PgRoot `"" + $PgRoot + "`"")
        exit 3
    }
    Write-Output $karar.mesaj
    exit 1
} finally {
    Restore-MdrmCallerEnv
}
$kayitKok = Join-Path $RuntimeRoot "backup\kaplama-kok.txt"
if (Test-Path -LiteralPath $kayitKok) {
    Remove-Item -LiteralPath $kayitKok -Force
    Write-Output "kaplama-kok.txt silindi."
}
$clm = Test-MdrmBpClmDinleme
Write-Output ("BP-CLM 443=" + [string]$clm.p443 + " 80=" + [string]$clm.p80)
Write-Output "Yerinde yükseltme tamam. Sırlar yazdırılmadı."
}
} finally {
    Restore-MdrmCallerEnv
}
if ($null -ne $yukseltCikis) { exit $yukseltCikis }
