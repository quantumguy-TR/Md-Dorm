# Alembic göçü. Parametresiz çağrı yazmaz. Sır her çıkışta silinir.
# İlk kurulum -Mod ilk -Database mdorm_dev -OnayIlkKurulum ister.
# Klon -Mod klon -Database mdorm_restore_... canlı ada yazmaz.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidateSet("ilk", "klon", "yerinde")][string]$Mod,
    [Parameter(Mandatory = $true)][string]$Database,
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [switch]$OnayIlkKurulum,
    [switch]$OnayYerinde,
    [string]$OnayMetni,
    [string]$ProvaDosyasi,
    [string]$YedekSha256,
    [string]$Now,
    [string]$AnahtarDosyasi = "",
    [string]$KodKoku = ""
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
if ($Mod -eq "ilk" -and -not $OnayIlkKurulum) { throw "İlk kurulum -OnayIlkKurulum ister. Yazılmadı." }
if ($Mod -eq "yerinde" -and (-not $OnayYerinde -or -not $ProvaDosyasi -or -not $YedekSha256 -or -not $Now)) { throw "Yerinde göç prova kanıtı ister. Yazılmadı." }
$split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
$data = [string]$split.pgdata
$secretFile = [string]$split.secret_file
if (-not (Test-Path -LiteralPath $secretFile)) { throw "Sır dosyası PG kökünde yok. Runtime'a kopyalanmadı." }
$venvPython = [string]$split.python
$psql = [string]$split.psql
Invoke-MdrmPathGuard -Path ([string]$split.runtime_root) -Root ([string]$split.runtime_root)
Invoke-MdrmPathGuard -Path $data -Root ([string]$split.pg_root)
Invoke-MdrmPathGuard -Path $psql -Root ([string]$split.pg_root)
Invoke-MdrmPathGuard -Path $venvPython -Root ([string]$split.runtime_root)
Invoke-MdrmPathGuard -Path ([string]$split.attest_sql) -Root ([string]$split.runtime_root)
$bootstrapPw = $null
$sirOnce = $null
$klonSir = $null
$klonEnvanter = $null
Push-Location ([string]$split.runtime_root)
try {
    if ($Mod -eq "klon") { $sirOnce = Get-MdrmSirOzet -Kok ([string]$split.runtime_root) -Python $venvPython }
    Push-MdrmCallerEnv -Name "PYTHONIOENCODING" -Value "utf-8"
    if ($Mod -eq "ilk") {
        & (Join-Path $PSScriptRoot "Yedek-Veritabani.ps1") -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -Database "mdorm_dev" -AnahtarDosyasi $AnahtarDosyasi
    }
    Import-MdrmSecretEnv -Path $secretFile
    $bootstrapPw = [string]$env:MDORM_PG_SUPER_PASSWORD
    Remove-Item Env:MDORM_PG_SUPER_PASSWORD -ErrorAction SilentlyContinue
    if (-not $bootstrapPw) { throw "Proje bootstrap sırı yok. Göç yok. Rol yükseltilmedi." }
    Push-MdrmCallerEnv -Name "PGPASSWORD" -Value ([string]$env:MDORM_DB_OWNER_PASSWORD)
    $probe = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_owner","-d",$Database,"-v","ON_ERROR_STOP=1","-At","-F","|","-c","SELECT current_database(), inet_server_port(), coalesce(inet_server_addr()::text, '')")
    if ($probe.ExitCode -ne 0 -or -not $probe.Text) { throw "Hedef oturum okunamadı. Göç yok." }
    $parts = $probe.Text.Split("|")
    $prova = $null
    if ($Mod -eq "yerinde") {
        if (-not (Test-Path -LiteralPath $ProvaDosyasi)) { throw "Prova dosyası yok. Yazılmadı." }
        $provaReader = New-Object System.IO.StreamReader($ProvaDosyasi, $true)
        try { $prova = $provaReader.ReadToEnd() | ConvertFrom-Json } finally { [void]$provaReader.Close() }
    }
    $facts = @{
        mode = $Mod
        database = $Database
        onay_ilk = [bool]$OnayIlkKurulum
        onay_yerinde = [bool]$OnayYerinde
        onay_metni = [string]$OnayMetni
        yedek_sha256 = [string]$YedekSha256
        now = [string]$Now
        prova = $prova
        source_url = [string]$env:MDORM_DATABASE_URL_OWNER
        live_database = [string]$parts[0]
        live_port = [string]$parts[1]
        live_host = [string]$parts[2]
        project_port = [string]$env:PGPORT
        expected_data_directory = [IO.Path]::GetFullPath($data)
        pg_root = [string]$split.pg_root
        runtime_root = [string]$split.runtime_root
        pgdata_reparse = $false
        install_reparse = $false
        ancestor_reparse = $false
    } | ConvertTo-Json -Compress -Depth 6
    $planRaw = Invoke-MdrmNative -FilePath $venvPython -ArgumentList @("-s","-c","import json,sys; from mdorm.cutover import plan_migration_connection; from mdorm.machine_io import read_json_stdin, write_json; write_json(plan_migration_connection(read_json_stdin()))") -StdinText $facts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "Göç hedefi kapandı. Yazılmadı." }
    $plan = $planRaw.Text | ConvertFrom-Json
    if (-not $plan.uygun -or -not $plan.alembic) { throw $plan.mesaj }
    if ($Mod -eq "klon" -and ($plan.veritabani -eq "mdorm_dev" -or $plan.canli_yazilir)) { throw "Klon canlı veritabanına yazamaz." }
    Push-MdrmCallerEnv -Name "MDORM_RETARGET_DATABASE" -Value ([string]$plan.veritabani)
    $retarget = Invoke-MdrmNative -FilePath $venvPython -ArgumentList @("-s","-c","import os; from mdorm.cutover import retarget_owner_url; print(retarget_owner_url(os.environ['MDORM_DATABASE_URL_OWNER'], os.environ['MDORM_RETARGET_DATABASE']), end='')") -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($retarget.ExitCode -ne 0 -or -not $retarget.Text) { throw "Bağlantı hedefe çevrilemedi. Göç yok." }
    Push-MdrmCallerEnv -Name "MDORM_DATABASE_URL_OWNER" -Value ([string]$retarget.Text)
    if ($env:MDORM_MIGRATION_DATA_DIRECTORY -and ([IO.Path]::GetFullPath($env:MDORM_MIGRATION_DATA_DIRECTORY) -ne [IO.Path]::GetFullPath($data))) {
        throw "MDORM_MIGRATION_DATA_DIRECTORY PG köküyle çelişiyor. Göç yok."
    }
    $attestFile = [string]$split.attest_sql
    if (-not (Test-Path -LiteralPath $attestFile)) { throw "Küme tanığı yok. Göç yok. Rol yükseltilmedi." }
    Push-MdrmCallerEnv -Name "PGPASSWORD" -Value ([string]$bootstrapPw)
    $mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_bootstrap","-d",[string]$plan.veritabani,"-v","ON_ERROR_STOP=1","-f",$attestFile)
    if ($mdrmNative.ExitCode -ne 0) { throw "Küme tanığı yalnız hedefte kurulamadı. Göç yok. Rol yükseltilmedi." }
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    $bootstrapPw = $null
    Push-MdrmCallerEnv -Name "PGPASSWORD" -Value ([string]$env:MDORM_DB_OWNER_PASSWORD)
    Push-MdrmCallerEnv -Name "MDORM_MIGRATION_MODE" -Value $Mod
    Push-MdrmCallerEnv -Name "MDORM_MIGRATION_DATABASE" -Value ([string]$plan.veritabani)
    Push-MdrmCallerEnv -Name "MDORM_MIGRATION_PORT" -Value ([string]$env:PGPORT)
    Push-MdrmCallerEnv -Name "MDORM_MIGRATION_DATA_DIRECTORY" -Value ([IO.Path]::GetFullPath($data))
    Assert-MdrmUpgradeWrite -Path ([string]$split.manifest) -Split $split
    $alembicKok = if ($KodKoku) { [IO.Path]::GetFullPath($KodKoku) } else { [string]$split.runtime_root }
    $alembicIni = Join-Path $alembicKok "alembic.ini"
    if (-not (Test-Path -LiteralPath $alembicIni)) { throw "Paket alembic.ini yok. Göç yok." }
    $mdrmNative = Invoke-MdrmNative -FilePath $venvPython -ArgumentList @("-s","-m","alembic","-c",$alembicIni,"upgrade","head") -WorkingDirectory $alembicKok -TimeoutSec 7200 -ChildEnvironment @{ PYTHONPATH = $alembicKok }
    if ($mdrmNative.ExitCode -ne 0) {
        $gocHata = [string]$mdrmNative.Stderr
        if ($gocHata.Length -gt 500) { $gocHata = $gocHata.Substring($gocHata.Length - 500) }
        throw ("Göç başarısız. " + $gocHata)
    }
    $lokRaw = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_owner","-d",[string]$plan.veritabani,"-At","-c","SELECT code FROM location WHERE cardinality(scope_sektor) = 0 AND cardinality(scope_firma) = 0 ORDER BY code")
    $lokExit = $lokRaw.ExitCode
    $orgRaw = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_owner","-d",[string]$plan.veritabani,"-At","-c","SELECT code FROM org_unit WHERE cardinality(scope_sektor) = 0 AND cardinality(scope_firma) = 0 ORDER BY code")
    $orgExit = $orgRaw.ExitCode
    if ($lokExit -ne 0 -or $orgExit -ne 0) { throw "Boş kapsam envanteri okunamadı." }
    $lokItems = @()
    $orgItems = @()
    foreach ($line in ($lokRaw.Text -split "`n")) { $code = ([string]$line).Trim(); if ($code) { $lokItems += $code } }
    foreach ($line in ($orgRaw.Text -split "`n")) { $code = ([string]$line).Trim(); if ($code) { $orgItems += $code } }
    Write-Output ("Bos kapsam lokasyon {0}: {1}" -f $lokItems.Count, ($lokItems -join ","))
    Write-Output ("Bos kapsam org {0}: {1}" -f $orgItems.Count, ($orgItems -join ","))
    $provaHedef = $ProvaDosyasi
    if (-not $provaHedef) {
        if ($Mod -eq "klon") {
            $klonEnvanter = Join-Path ([IO.Path]::GetTempPath()) ("mdorm-klon-envanter-" + [guid]::NewGuid().ToString("N") + ".json")
            $provaHedef = $klonEnvanter
        }
        else { $provaHedef = Join-Path ([string]$split.backup_dir) "yerinde-prova.json" }
    }
    $lokSayi = @($lokItems).Count
    $orgSayi = @($orgItems).Count
    Write-MdrmProvaEnvanter -Path $provaHedef -LokasyonSayisi $lokSayi -LokasyonKodlari ($lokItems -join ",") -OrgSayisi $orgSayi -OrgKodlari ($orgItems -join ",") -PythonExe $venvPython
    $afterRun = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_owner","-d",[string]$plan.veritabani,"-At","-c","SELECT current_database()")
    $after = $afterRun.Text.Trim()
    if ($after -ne $plan.veritabani) { throw "Göçten sonra oturum hedefte değil. Yetki verilmedi." }
    if ($Mod -eq "ilk" -or $Mod -eq "yerinde") {
        $connectFacts = @{ mode = "ilk"; onay_ilk = $true; database = [string]$plan.veritabani; live_database = $after }
        $connectCode = "import json,sys; from mdorm.cutover import plan_initial_app_connect; from mdorm.machine_io import read_json_stdin, write_json; write_json(plan_initial_app_connect(read_json_stdin()))"
        $grantMode = $(if ($Mod -eq "yerinde") { "yerinde" } else { "ilk" })
    } else {
        $connectFacts = @{ database = [string]$plan.veritabani; live_database = $after }
        $connectCode = "import json,sys; from mdorm.cutover import plan_clone_app_connect; from mdorm.machine_io import read_json_stdin, write_json; write_json(plan_clone_app_connect(read_json_stdin()))"
        $grantMode = "klon"
    }
    $connectRaw = Invoke-MdrmNative -FilePath $venvPython -ArgumentList @("-s","-c",$connectCode) -StdinText ($connectFacts | ConvertTo-Json -Compress) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($connectRaw.ExitCode -ne 0 -or -not $connectRaw.Text) { throw "Uygulama CONNECT planı kapandı. Yazılmadı." }
    $connectPlan = $connectRaw.Text | ConvertFrom-Json
    if (-not $connectPlan.uygun -or $connectPlan.sql -ne ("GRANT CONNECT ON DATABASE " + $plan.veritabani + " TO mdorm_app")) { throw "Uygulama CONNECT yalnız seçilen kopyaya yazılır." }
    if ($connectPlan.sql -match "TEMP|PUBLIC|ALTER ROLE|CREATEDB") { throw "Uygulama CONNECT ifadesi dar değil. Yazılmadı." }
    if ($Mod -eq "klon" -and $connectPlan.sql -match "mdorm_dev") { throw "Uygulama CONNECT ifadesi dar değil. Yazılmadı." }
    if ($Mod -eq "ilk" -and $plan.veritabani -ne "mdorm_dev") { throw "İlk kurulum yalnız mdorm_dev. Yazılmadı." }
    $yetkiDosya = Join-Path $alembicKok "deploy\sql\02_grant_app.sql"
    if (-not (Test-Path -LiteralPath $yetkiDosya)) { $yetkiDosya = "" }
    $mdrmNative = Invoke-MdrmNative -FilePath $psql -ArgumentList @("-h","127.0.0.1","-p",[string]$env:PGPORT,"-U","mdorm_owner","-d",[string]$plan.veritabani,"-v","ON_ERROR_STOP=1","-v",("mdorm_grant_database=" + $plan.veritabani),"-v",("mdorm_grant_mode=" + $grantMode),"-f",$(if ($yetkiDosya) { $yetkiDosya } else { [string]$split.grant_sql }))
    if ($mdrmNative.ExitCode -ne 0) { throw "Uygulama rolü yetkisi verilemedi." }
    if ($Mod -eq "klon") {
        $klonSir = Join-Path ([IO.Path]::GetTempPath()) ("mdorm-klon-" + $Database + "-" + [guid]::NewGuid().ToString("N"))
        $sir = $klonSir
    } else {
        $sir = Join-Path ([string]$split.runtime_root) "sir"
    }
    New-Item -ItemType Directory -Force -Path $sir | Out-Null
    $biletDosya = Join-Path $sir "karar.bilet"
    $biletKur = Invoke-MdrmNative -FilePath $venvPython -ArgumentList @("-s","-c","import os; from pathlib import Path; from mdorm.grants import bilet_dosyaya, bilet_kur_sahip, bilet_oku, bilet_uret; p=Path(os.environ['MDORM_BILET_DOSYA']); p.parent.mkdir(parents=True, exist_ok=True); bilet_dosyaya(p, bilet_uret()) if not p.is_file() else None; bilet_kur_sahip(os.environ['MDORM_DATABASE_URL_OWNER'], bilet_oku(p))") -ChildEnvironment @{ PYTHONPATH = $alembicKok; MDORM_BILET_DOSYA = $biletDosya; MDORM_DATABASE_URL_OWNER = [string]$env:MDORM_DATABASE_URL_OWNER }
    if ($biletKur.ExitCode -ne 0) { throw "Karar bileti yazılamadı. Uygulama başlatılmadı." }
    if (Test-MdrmWindows) { Protect-MdrmPrivateFile -Path $biletDosya }
    $saglikBilet = Join-Path $sir "saglik.bilet"
    $saglikKur = Invoke-MdrmNative -FilePath $venvPython -ArgumentList @("-s","-c","import os; from pathlib import Path; from mdorm.grants import bilet_dosyaya, bilet_uret; p=Path(os.environ['MDORM_BILET_DOSYA']); bilet_dosyaya(p, bilet_uret()) if not p.is_file() else None") -ChildEnvironment @{ PYTHONPATH = $alembicKok; MDORM_BILET_DOSYA = $saglikBilet }
    if ($saglikKur.ExitCode -ne 0) { throw "Yerel sağlık bileti yazılamadı. Uygulama başlatılmadı." }
    if (Test-MdrmWindows) { Protect-MdrmPrivateFile -Path $saglikBilet }
} finally {
    if ($klonSir -and (Test-Path -LiteralPath $klonSir)) { Remove-Item -LiteralPath $klonSir -Recurse -Force -ErrorAction SilentlyContinue }
    if ($klonEnvanter -and (Test-Path -LiteralPath $klonEnvanter)) { Remove-Item -LiteralPath $klonEnvanter -Force -ErrorAction SilentlyContinue }
    $sirBozuk = $false
    if ($null -ne $sirOnce) {
        $sirSonra = Get-MdrmSirOzet -Kok ([string]$split.runtime_root) -Python $venvPython
        if ($sirSonra -ne $sirOnce) {
            Write-Output "KALDI. Canli sir dizini klon sirasinda degisti. SHA veya yazilma zamani ayni degil. Cikis 1."
            $sirBozuk = $true
        }
    }
    $bootstrapPw = $null
    Restore-MdrmCallerEnv
    Pop-Location
    if ($sirBozuk) { exit 1 }
}
Write-Output "Göç başarılı. Uygulama rolü kısıtlandı. Sırlar yazdırılmadı."
