# RabbitMQ laboratuvari. MSI, hizmet, PATH, kayit ve guvenlik duvari degismez.
# ERLANG_HOME ve RABBITMQ_* yalniz cocuk surecin ortamindadir.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][ValidateSet("Kur", "Baslat", "Durdur", "Durum")][string]$Islem,
    [Parameter(Mandatory = $true)][string]$InstallRoot,
    [string]$ArsivKlasoru,
    [int]$Port = 0,
    [int]$EpmdPort = 0,
    [int]$DagitimPort = 0,
    [ValidateRange(30, 600)][int]$BaslatSaniye = 180
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $InstallRoot
$root = [IO.Path]::GetFullPath($InstallRoot).TrimEnd("\")
Test-MdrmReparseChain -Path $root -Mesaj "Kurulum kökü yeniden ayrıştırma noktası. Yazılmadı."
$lab = Join-Path $root "lab\rabbitmq"
$labFull = [IO.Path]::GetFullPath($lab)
if (-not $labFull.StartsWith($root + "\", [StringComparison]::OrdinalIgnoreCase)) {
    throw "Laboratuvar yolu kurulum kökünün dışında."
}
$erlangDir = Join-Path $lab "erlang"
$serverDir = Join-Path $lab "server"
$baseDir = Join-Path $lab "base"
$runDir = Join-Path $lab "run"
$secretDir = Join-Path $lab "secrets"
$pyOrtam = @{ PYTHONPATH = (Get-MdrmPackageRoot) }

function Convert-MdrmChildEnv {
    param($Map)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.UseShellExecute = $false
    foreach ($key in @($Map.Keys)) { $psi.EnvironmentVariables[$key] = [string]$Map[$key] }
    return $psi.EnvironmentVariables
}

function Start-MdrmChild {
    param([string]$File, [string]$Arguments, [string]$Work, $Map)
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $File
    $psi.Arguments = $Arguments
    $psi.WorkingDirectory = $Work
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    foreach ($key in @($Map.Keys)) { $psi.EnvironmentVariables[$key] = [string]$Map[$key] }
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    [void]$proc.Start()
    return $proc
}

function Get-MdrmRabbitEnv {
    param([string]$ErlangHome, [string]$Cookie, [string]$LabHome)
    $conf = Join-Path $baseDir "rabbitmq"
    $drive = $LabHome.Substring(0, 2)
    $homePath = $LabHome.Substring(2)
    return @{
        ERLANG_HOME = $ErlangHome
        HOME = $LabHome
        HOMEDRIVE = $drive
        HOMEPATH = $homePath
        USERPROFILE = $LabHome
        RABBITMQ_BASE = $baseDir
        RABBITMQ_CONFIG_FILE = $conf
        RABBITMQ_MNESIA_BASE = (Join-Path $baseDir "mnesia")
        RABBITMQ_LOG_BASE = (Join-Path $baseDir "log")
        RABBITMQ_PID_FILE = (Join-Path $runDir "rabbit.pid")
        RABBITMQ_ENABLED_PLUGINS_FILE = (Join-Path $baseDir "enabled_plugins")
        RABBITMQ_CONF_ENV_FILE = (Join-Path $baseDir "rabbitmq-env.bat")
        RABBITMQ_ERLANG_COOKIE = $Cookie
        RABBITMQ_NODENAME = "mdormlab@127.0.0.1"
        RABBITMQ_USE_LONGNAME = "true"
        ERL_EPMD_ADDRESS = "127.0.0.1"
        ERL_EPMD_PORT = [string](Get-Content -LiteralPath (Join-Path $runDir "epmd.port") | Select-Object -First 1)
    }
}

function Format-MdrmCmdLine {
    param([string[]]$ArgumentList, [string]$LogPath)
    $quoted = @()
    foreach ($part in $ArgumentList) {
        $quoted += '"' + ($part -replace '"', '') + '"'
    }
    $inner = $quoted -join " "
    if ($LogPath) { $inner = $inner + ' > "' + $LogPath + '" 2>&1' }
    return '/d /s /c "' + $inner + '"'
}

function Get-MdrmCtlTail {
    param([string]$LogPath, [string]$Secret)
    if (-not (Test-Path -LiteralPath $LogPath)) { return "ctl gunlugu yok" }
    $text = (Get-Content -LiteralPath $LogPath -Tail 12) -join " | "
    if ($Secret) { $text = $text.Replace($Secret, "***") }
    if ($text.Length -gt 500) { return $text.Substring($text.Length - 500) }
    return $text
}

function Write-MdrmText {
    param([string]$Path, [string]$Text)
    $utf8 = New-Object System.Text.UTF8Encoding $false
    $normalized = $Text -replace '(?<!\r)\n', "`r`n"
    [void][IO.File]::WriteAllText($Path, $normalized, $utf8)
}

function Invoke-MdrmOrphanStop {
    param([string]$ErlangRoot, [int]$EpmdPort, [string]$NodeName, [string]$BasePath)
    $rows = @()
    foreach ($proc in @(Get-CimInstance -ClassName Win32_Process -ErrorAction SilentlyContinue)) {
        $name = [string]$proc.Name
        if ($name -ne "epmd.exe" -and $name -ne "erl.exe" -and $name -ne "werl.exe") { continue }
        $rows += @{ pid = [int]$proc.ProcessId; exe = [string]$proc.ExecutablePath; command = [string]$proc.CommandLine }
    }
    $facts = @{
        erlang_root = $ErlangRoot
        epmd_port = $EpmdPort
        node = $NodeName
        base = $BasePath
        processes = @($rows)
    } | ConvertTo-Json -Compress -Depth 6
    $planRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.rabbit_lab","yetim") -StdinText $facts -ChildEnvironment $pyOrtam
    if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "Yetim planı yok. Kimse durdurulmadı." }
    $plan = $planRaw.Text | ConvertFrom-Json
    if (-not $plan.uygun) { throw $plan.mesaj }
    if (-not $plan.durdur) { return $false }
    foreach ($item in @($plan.pids)) {
        if ([int]$item -eq 3884) { throw "PID 3884 durdurulmaz." }
        $again = Get-Process -Id ([int]$item) -ErrorAction SilentlyContinue
        if (-not $again) { continue }
        $path = [string]$again.Path
        if (-not $path.StartsWith($ErlangRoot + "\", [StringComparison]::OrdinalIgnoreCase)) {
            throw "Yabancı yürütülebilir. Durdurulmadı."
        }
        Stop-Process -Id ([int]$item) -ErrorAction Stop
    }
    return $true
}

function Find-OneFile {
    param([string]$Path, [string]$Name, [scriptblock]$Prefer)
    $hits = @(Get-ChildItem -LiteralPath $Path -Filter $Name -Recurse -File -ErrorAction SilentlyContinue)
    if ($Prefer) {
        $chosen = @($hits | Where-Object { & $Prefer $_ })
        if ($chosen.Count -ge 1) { $hits = $chosen }
    }
    if ($hits.Count -lt 1) { throw "$Name arşivde yok. Açık dosya kullanılmadı." }
    return $hits[0].FullName
}

function Expand-MdrmZip {
    param([string]$Zip, [string]$Destination)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($Zip)
    try {
        $destFull = [IO.Path]::GetFullPath($Destination).TrimEnd("\") + "\"
        foreach ($entry in $archive.Entries) {
            $name = $entry.FullName.Replace("/", "\")
            if ($name.StartsWith("\") -or $name.Contains("..")) { throw "Arşiv yolu güvenli değil." }
            $target = [IO.Path]::GetFullPath((Join-Path $Destination $name))
            if (-not $target.StartsWith($destFull, [StringComparison]::OrdinalIgnoreCase)) {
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
}

function Read-MdrmPorts {
    $listening = (Get-MdrmListeningPorts) -join ","
    $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.rabbit_lab","portlar","--dinlenen",[string]$listening,"--amqp",[string]$Port,"--epmd",[string]$EpmdPort,"--dagitim",[string]$DagitimPort) -ChildEnvironment $pyOrtam
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Laboratuvar portu seçilmedi." }
    $plan = $raw.Text | ConvertFrom-Json
    if (-not $plan.uygun) { throw $plan.mesaj }
    return $plan
}

if ($Islem -eq "Kur") {
    if (-not $ArsivKlasoru) { throw "Kur, önceden indirilmiş arşiv klasörü ister. İndirme yok." }
    $archiveDir = [IO.Path]::GetFullPath($ArsivKlasoru)
    Test-MdrmReparseChain -Path $archiveDir -Mesaj "Arşiv klasörü yeniden ayrıştırma noktası."
    $pinArgs = @("-m", "mdorm.rabbit_lab", "pin", "--dizin", $archiveDir, "--ad", "otp_win64_27.3.4.zip", "--ad", "rabbitmq-server-windows-4.1.4.zip")
    $pinRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList (@("-s") + $pinArgs) -ChildEnvironment $pyOrtam
    if ($pinRaw.ExitCode -ne 0 -or -not $pinRaw.Text) { throw "Arşiv özeti uyuşmuyor. Açılmadı." }
    $pin = $pinRaw.Text | ConvertFrom-Json
    if (-not $pin.uygun) { throw $pin.mesaj }
    if ((Test-Path -LiteralPath $erlangDir) -or (Test-Path -LiteralPath $serverDir)) {
        throw "Laboratuvar arşivi duruyor. Üzerine açılmadı."
    }
    New-Item -ItemType Directory -Force -Path $lab | Out-Null
    New-Item -ItemType Directory -Path $erlangDir | Out-Null
    New-Item -ItemType Directory -Path $serverDir | Out-Null
    Expand-MdrmZip -Zip (Join-Path $archiveDir "otp_win64_27.3.4.zip") -Destination $erlangDir
    Expand-MdrmZip -Zip (Join-Path $archiveDir "rabbitmq-server-windows-4.1.4.zip") -Destination $serverDir
    $erl = Find-OneFile $erlangDir "erl.exe" { param($item) $item.Directory.Name -eq "bin" -and (Test-Path -LiteralPath (Join-Path $item.Directory.Parent.FullName "lib")) }
    $bat = Find-OneFile $serverDir "rabbitmq-server.bat" $null
    if (-not $erl.StartsWith($labFull + "\", [StringComparison]::OrdinalIgnoreCase)) { throw "erl.exe laboratuvarın dışında." }
    if (-not $bat.StartsWith($labFull + "\", [StringComparison]::OrdinalIgnoreCase)) { throw "rabbitmq-server.bat laboratuvarın dışında." }
    Set-Content -LiteralPath (Join-Path $lab "KURULDU.txt") -Value "otp_win64_27.3.4.zip rabbitmq-server-windows-4.1.4.zip" -Encoding ascii
    Write-Output "RabbitMQ laboratuvarı açıldı. Hizmet kurulmadı. PATH değişmedi."
    return
}

$erl = $null
$bat = $null
if ($Islem -ne "Durum" -or (Test-Path -LiteralPath $erlangDir)) {
    if ($Islem -eq "Baslat") {
        $erl = Find-OneFile $erlangDir "erl.exe" { param($item) $item.Directory.Name -eq "bin" -and (Test-Path -LiteralPath (Join-Path $item.Directory.Parent.FullName "lib")) }
        $bat = Find-OneFile $serverDir "rabbitmq-server.bat" $null
    }
}

function Get-MdrmCookie {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return ([BitConverter]::ToString($bytes) -replace "-", "").ToLower()
}

function Get-MdrmCookieFact {
    param([string]$Path)
    $fact = @{ exists = $false; text = ""; owner_sid = ""; aces = @() }
    if (-not (Test-Path -LiteralPath $Path)) { return $fact }
    $fact.exists = $true
    $fact.text = ([IO.File]::ReadAllText($Path)).Trim()
    $acl = Get-Acl -LiteralPath $Path
    $fact.owner_sid = $acl.GetOwner([Security.Principal.SecurityIdentifier]).Value
    foreach ($rule in $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier])) {
        $fact.aces += @{ sid = [string]$rule.IdentityReference.Value; access = $rule.AccessControlType.ToString(); rights = $rule.FileSystemRights.ToString() }
    }
    return $fact
}

function Set-MdrmPrivateCookie {
    param([string]$Path, [string]$Value)
    $user = $env:USERNAME
    if (Test-Path -LiteralPath $Path) {
        $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/grant:r", "${user}:(M)")
        if ($mdrmNative.ExitCode -ne 0) { throw "Çerez için sahip yazması verilemedi. Everyone veya Users eklenmedi." }
    }
    $tmp = Join-Path (Split-Path -LiteralPath $Path) (".erlang.cookie." + [guid]::NewGuid().ToString("N"))
    try {
        $utf8 = New-Object System.Text.UTF8Encoding $false
        [void][IO.File]::WriteAllText($tmp, $Value, $utf8)
        $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($tmp, "/inheritance:r")
        $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($tmp, "/grant:r", "${user}:(R)")
        Move-Item -LiteralPath $tmp -Destination $Path -Force
    } finally {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
    }
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/inheritance:r")
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/remove", "*S-1-1-0")
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/remove", "*S-1-5-32-545")
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/remove", "*S-1-5-11")
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/grant:r", "${user}:(R)")
}

if ($Islem -eq "Baslat") {
    if (-not (Test-Path -LiteralPath (Join-Path $lab "KURULDU.txt"))) { throw "Kurulum yok. Önce Kur." }
    $existing = Join-Path $runDir "rabbit.pid"
    if (Test-Path -LiteralPath $existing) {
        $existingId = [int](Get-Content -LiteralPath $existing | Select-Object -First 1)
        if (Get-Process -Id $existingId -ErrorAction SilentlyContinue) { throw "Laboratuvar zaten çalışıyor. İkinci süreç açılmadı." }
    }
    New-Item -ItemType Directory -Force -Path $baseDir, $runDir, $secretDir, (Join-Path $baseDir "log"), (Join-Path $baseDir "mnesia") | Out-Null
    $chosen = Read-MdrmPorts
    Set-Content -LiteralPath (Join-Path $runDir "epmd.port") -Value ([string]$chosen.epmd) -Encoding ascii
    @"
listeners.tcp.default = 127.0.0.1:$($chosen.amqp)
distribution.listener.interface = 127.0.0.1
distribution.listener.port_range.min = $($chosen.dagitim)
distribution.listener.port_range.max = $($chosen.dagitim)
"@ | Set-Content -LiteralPath (Join-Path $baseDir "rabbitmq.conf") -Encoding ascii
    Set-Content -LiteralPath (Join-Path $baseDir "enabled_plugins") -Value "[]." -Encoding ascii
    $cookiePaths = @(
        (Join-Path $labFull ".erlang.cookie"),
        (Join-Path $baseDir ".erlang.cookie"),
        (Join-Path $secretDir ".erlang.cookie")
    )
    $cookieFacts = @{ files = @() }
    foreach ($cookieFile in $cookiePaths) { $cookieFacts.files += @(Get-MdrmCookieFact $cookieFile) }
    $cookiePlanRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.rabbit_lab","cerez") -StdinText ($cookieFacts | ConvertTo-Json -Compress -Depth 6) -ChildEnvironment $pyOrtam
    if ($cookiePlanRaw.ExitCode -ne 0 -or -not $cookiePlanRaw.Text) { throw "Çerez kararı yok. Broker başlatılmadı." }
    $cookiePlan = $cookiePlanRaw.Text | ConvertFrom-Json
    if ($cookiePlan.eylem -eq "kullan") {
        $cookie = ([IO.File]::ReadAllText($cookiePaths[[int]$cookiePlan.kaynak])).Trim().ToLower()
        if ($cookiePlan.yenile) {
            foreach ($index in @($cookiePlan.yenile)) {
                Set-MdrmPrivateCookie -Path $cookiePaths[[int]$index] -Value $cookie
            }
        }
    } else {
        $cookie = Get-MdrmCookie
        foreach ($cookieFile in $cookiePaths) { Set-MdrmPrivateCookie -Path $cookieFile -Value $cookie }
    }
    $erlangHome = Split-Path (Split-Path $erl)
    $ertsBins = @(Get-ChildItem -LiteralPath $erlangHome -Directory -Filter "erts-*" | Where-Object { Test-Path -LiteralPath (Join-Path $_.FullName "bin\erlexec.dll") })
    if ($ertsBins.Count -ne 1) { throw "erts dizini tek değil. erl.ini yazılmadı. Broker başlatılmadı." }
    $ertsBin = Join-Path $ertsBins[0].FullName "bin"
    $pidFile = Join-Path $runDir "rabbit.pid"
    $iniPath = Join-Path $erlangHome "bin\erl.ini"
    $mdrmNative = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.rabbit_lab","erlini","--bindir",$ertsBin,"--rootdir",$erlangHome,"--cikti",$iniPath) -ChildEnvironment $pyOrtam
    if ($mdrmNative.ExitCode -ne 0) { throw "erl.ini yazılmadı. Broker başlatılmadı." }
    Write-MdrmText -Path (Join-Path $baseDir "rabbitmq-env.bat") -Text @"
set "RABBITMQ_NODENAME=mdormlab@127.0.0.1"
set "RABBITMQ_USE_LONGNAME=true"
set "RABBITMQ_BASE=$baseDir"
set "RABBITMQ_LOG_BASE=$baseDir\log"
set "RABBITMQ_MNESIA_BASE=$baseDir\mnesia"
set "RABBITMQ_PID_FILE=$pidFile"
set "ERLANG_HOME=$erlangHome"
set "ERL_EPMD_ADDRESS=127.0.0.1"
set "ERL_EPMD_PORT=$($chosen.epmd)"
"@
    $map = Get-MdrmRabbitEnv -ErlangHome $erlangHome -Cookie $cookie -LabHome $labFull
    $epmd = Join-Path $ertsBin "epmd.exe"
    if (-not (Test-Path -LiteralPath $epmd)) { throw "epmd.exe laboratuvar OTP içinde yok. Başka epmd açılmadı." }
    $epmdProc = Start-MdrmChild -File $epmd -Arguments ("-address 127.0.0.1 -port " + $chosen.epmd) -Work $baseDir -Map $map
    Set-Content -LiteralPath (Join-Path $runDir "epmd.pid") -Value ([string]$epmdProc.Id) -Encoding ascii
    Set-Content -LiteralPath (Join-Path $runDir "epmd.exe") -Value $epmd -Encoding ascii
    Set-Content -LiteralPath (Join-Path $runDir "epmd.port") -Value ([string]$chosen.epmd) -Encoding ascii
    $homeDrive = $labFull.Substring(0, 2)
    $homePath = $labFull.Substring(2)
    $brokerBat = Join-Path $runDir "broker-start.bat"
    Write-MdrmText -Path $brokerBat -Text @"
@echo off
set "ERLANG_HOME=$erlangHome"
set "RABBITMQ_BASE=$baseDir"
set "RABBITMQ_CONFIG_FILE=$baseDir\rabbitmq"
set "RABBITMQ_MNESIA_BASE=$baseDir\mnesia"
set "RABBITMQ_LOG_BASE=$baseDir\log"
set "RABBITMQ_PID_FILE=$pidFile"
set "RABBITMQ_ENABLED_PLUGINS_FILE=$baseDir\enabled_plugins"
set "RABBITMQ_NODENAME=mdormlab@127.0.0.1"
set "RABBITMQ_USE_LONGNAME=true"
set "ERL_EPMD_ADDRESS=127.0.0.1"
set "ERL_EPMD_PORT=$($chosen.epmd)"
set "HOME=$labFull"
set "HOMEDRIVE=$homeDrive"
set "HOMEPATH=$homePath"
set "USERPROFILE=$labFull"
echo broker_basliyor node=%RABBITMQ_NODENAME% pid=%RABBITMQ_PID_FILE% epmd=%ERL_EPMD_PORT%
if not exist "%ERLANG_HOME%\bin\erl.exe" (
  echo ERLANG_HOME erl.exe yok
  exit /b 1
)
call "$bat"
exit /b %ERRORLEVEL%
"@
    $cmd = Join-Path $env:SystemRoot "System32\cmd.exe"
    $brokerLog = Join-Path $runDir "broker.log"
    $server = Start-MdrmChild -File $cmd -Arguments (Format-MdrmCmdLine -ArgumentList @($brokerBat) -LogPath $brokerLog) -Work $baseDir -Map $map
    $deadline = (Get-Date).AddSeconds($BaslatSaniye)
    while (-not (Test-Path -LiteralPath $pidFile) -and (Get-Date) -lt $deadline) {
        if ($server.HasExited) { break }
        Start-Sleep -Seconds 1
    }
    if (-not (Test-Path -LiteralPath $pidFile)) {
        $code = "calisiyor"
        if ($server.HasExited) { $code = [string]$server.ExitCode } else { Stop-Process -Id $server.Id -ErrorAction SilentlyContinue }
        throw ("Broker kalkmadı. rabbit.pid yok. dugum=mdormlab@127.0.0.1 pid=" + $pidFile + " epmd=" + $chosen.epmd + " amqp=" + $chosen.amqp + " sure=" + $BaslatSaniye + " cikis=" + $code + ". connection.env yazilmadi. " + (Get-MdrmCtlTail $brokerLog $cookie))
    }
    $brokerId = [int](Get-Content -LiteralPath $pidFile | Select-Object -First 1)
    $broker = Get-Process -Id $brokerId -ErrorAction Stop
    $exe = $broker.Path
    if (-not $exe.StartsWith($labFull + "\", [StringComparison]::OrdinalIgnoreCase)) {
        throw "Broker yürütülebilir dosyası laboratuvarın dışında. Durdurulmadı."
    }
    $started = $broker.StartTime.ToUniversalTime().ToString("o")
    Set-Content -LiteralPath (Join-Path $runDir "rabbit.started") -Value $started -Encoding ascii
    Set-Content -LiteralPath (Join-Path $runDir "rabbit.exe") -Value $exe -Encoding ascii
    Set-Content -LiteralPath (Join-Path $runDir "rabbit.base") -Value $baseDir -Encoding ascii
    Set-Content -LiteralPath (Join-Path $runDir "amqp.port") -Value ([string]$chosen.amqp) -Encoding ascii
    $ctl = Join-Path (Split-Path $bat) "rabbitmqctl.bat"
    $user = "mdorm_lab"
    $password = Get-MdrmCookie
    $ctlMap = $map
    $waitLog = Join-Path $runDir "ctl-wait.log"
    $wait = Start-MdrmChild -File $cmd -Arguments (Format-MdrmCmdLine -ArgumentList @($ctl, "--timeout", "90", "wait", $pidFile) -LogPath $waitLog) -Work $baseDir -Map $ctlMap
    $waitDone = $wait.WaitForExit(120000)
    if (-not $waitDone) {
        try { $wait.Kill() } catch { }
        throw ("rabbitmqctl wait zaman asimi. dugum=mdormlab@127.0.0.1 pid=" + $pidFile + " epmd=" + $chosen.epmd + " amqp=" + $chosen.amqp + ". connection.env yazilmadi. " + (Get-MdrmCtlTail $waitLog $cookie))
    }
    if ($wait.ExitCode -ne 0) {
        throw ("rabbitmqctl wait basarisiz. dugum=mdormlab@127.0.0.1 pid=" + $pidFile + " epmd=" + $chosen.epmd + " amqp=" + $chosen.amqp + " cikis=" + $wait.ExitCode + ". connection.env yazilmadi. " + (Get-MdrmCtlTail $waitLog $cookie))
    }
    $add = Start-MdrmChild -File $cmd -Arguments (Format-MdrmCmdLine -ArgumentList @($ctl, "add_vhost", "mdorm_lab")) -Work $baseDir -Map $ctlMap
    $add.WaitForExit(60000) | Out-Null
    $userProc = Start-MdrmChild -File $cmd -Arguments (Format-MdrmCmdLine -ArgumentList @($ctl, "add_user", $user, $password)) -Work $baseDir -Map $ctlMap
    $userProc.WaitForExit(60000) | Out-Null
    if ($userProc.ExitCode -ne 0) {
        $change = Start-MdrmChild -File $cmd -Arguments (Format-MdrmCmdLine -ArgumentList @($ctl, "change_password", $user, $password)) -Work $baseDir -Map $ctlMap
        $change.WaitForExit(60000) | Out-Null
        if ($change.ExitCode -ne 0) { throw "Laboratuvar kullanıcısı yazılamadı. Parola yazdırılmadı. connection.env yazılmadı." }
    }
    $perm = Start-MdrmChild -File $cmd -Arguments (Format-MdrmCmdLine -ArgumentList @($ctl, "set_permissions", "-p", "mdorm_lab", $user, ".*", ".*", ".*")) -Work $baseDir -Map $ctlMap
    $perm.WaitForExit(60000) | Out-Null
    if ($perm.ExitCode -ne 0) { throw "Laboratuvar yetkisi yazılamadı. Parola yazdırılmadı. connection.env yazılmadı." }
    $guest = Start-MdrmChild -File $cmd -Arguments (Format-MdrmCmdLine -ArgumentList @($ctl, "delete_user", "guest")) -Work $baseDir -Map $ctlMap
    $guest.WaitForExit(60000) | Out-Null
    $usersLog = Join-Path $runDir "ctl-users.log"
    $users = Start-MdrmChild -File $cmd -Arguments (Format-MdrmCmdLine -ArgumentList @($ctl, "list_users") -LogPath $usersLog) -Work $baseDir -Map $ctlMap
    if (-not $users.WaitForExit(60000) -or $users.ExitCode -ne 0) {
        throw "Kullanıcı listesi okunamadı. connection.env yazılmadı."
    }
    $guestLeft = $false
    foreach ($line in @(Get-Content -LiteralPath $usersLog)) {
        if ($line.Trim() -match '^guest(\s|$)') { $guestLeft = $true }
    }
    if ($guestLeft) { throw "guest duruyor. connection.env yazılmadı." }
    $secret = Join-Path $secretDir "connection.env"
    Set-Content -LiteralPath $secret -Value ("MDORM_RABBIT_URL=amqp://{0}:{1}@127.0.0.1:{2}/mdorm_lab" -f $user, $password, $chosen.amqp) -Encoding ascii
    Protect-MdrmDirectory -Path $secretDir
    Write-Output "Laboratuvar dinliyor. Yönetim eklentisi kapalı. Parola yazdırılmadı."
    return
}

function Move-MdrmStale {
    $archive = Join-Path $runDir ("stale-" + [guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Path $archive | Out-Null
    foreach ($name in @("rabbit.pid", "rabbit.started", "rabbit.exe", "rabbit.base", "epmd.pid")) {
        $file = Join-Path $runDir $name
        if (Test-Path -LiteralPath $file) { Move-Item -LiteralPath $file -Destination (Join-Path $archive $name) }
    }
}

if ($Islem -eq "Durdur") {
    $pidFile = Join-Path $runDir "rabbit.pid"
    $startedFile = Join-Path $runDir "rabbit.started"
    $exeFile = Join-Path $runDir "rabbit.exe"
    $baseFile = Join-Path $runDir "rabbit.base"
    $epmdPortFile = Join-Path $runDir "epmd.port"
    $recordedEpmd = 0
    if (Test-Path -LiteralPath $epmdPortFile) { $recordedEpmd = [int](Get-Content -LiteralPath $epmdPortFile | Select-Object -First 1) }
    if (-not (Test-Path -LiteralPath $pidFile)) {
        $orphan = Invoke-MdrmOrphanStop -ErlangRoot $erlangDir -EpmdPort $recordedEpmd -NodeName "mdormlab@127.0.0.1" -BasePath $baseDir
        if ($orphan) {
            Remove-Item -LiteralPath (Join-Path $runDir "epmd.pid"), (Join-Path $runDir "epmd.exe"), $epmdPortFile -Force -ErrorAction SilentlyContinue
            Write-Output "Kayıtlı broker yok. Laboratuvar epmd veya erl durduruldu. Yabancı epmd durdurulmadı."
            return
        }
        Write-Output "Kayıtlı broker yok. Kimse durdurulmadı."
        return
    }
    $brokerId = [int](Get-Content -LiteralPath $pidFile | Select-Object -First 1)
    $recorded = ""
    if (Test-Path -LiteralPath $startedFile) { $recorded = [string](Get-Content -LiteralPath $startedFile | Select-Object -First 1) }
    $recordedExe = ""
    if (Test-Path -LiteralPath $exeFile) { $recordedExe = [string](Get-Content -LiteralPath $exeFile | Select-Object -First 1) }
    $recordedBase = ""
    if (Test-Path -LiteralPath $baseFile) { $recordedBase = [string](Get-Content -LiteralPath $baseFile | Select-Object -First 1) }
    $alive = Get-Process -Id $brokerId -ErrorAction SilentlyContinue
    $live = ""
    $exe = ""
    $command = ""
    if ($alive) {
        $live = $alive.StartTime.ToUniversalTime().ToString("o")
        $exe = [string]$alive.Path
        $query = "SELECT ProcessId, CommandLine FROM Win32_Process WHERE ProcessId = $brokerId"
        $row = @(Get-CimInstance -Query $query)
        if ($row.Count -eq 1) { $command = [string]$row[0].CommandLine }
    }
    $exeUnderLab = $exe -and $exe.StartsWith($labFull + "\", [StringComparison]::OrdinalIgnoreCase)
    $sameBase = $recordedBase -and ($recordedBase.TrimEnd("\") -eq $baseDir.TrimEnd("\"))
    if (-not $alive) { $baseMatch = $sameBase }
    else { $baseMatch = $sameBase -and ($exeUnderLab -or $command.Contains($baseDir)) }
    $facts = @{
        pid = $brokerId
        pid_alive = [bool]$alive
        recorded_start = $recorded
        live_start = $live
        exe = $exe
        recorded_exe = $recordedExe
        base = $baseDir
        recorded_base = $recordedBase
        command = $command
        base_eslesir = [bool]$baseMatch
        processes = @(@{ pid = $brokerId; ppid = 0; exe = $exe; command = $command })
    } | ConvertTo-Json -Compress -Depth 5
    $planRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.rabbit_lab","durdur") -StdinText $facts -ChildEnvironment $pyOrtam
    if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "Durdurma planı yok. Kimse durdurulmadı." }
    $plan = $planRaw.Text | ConvertFrom-Json
    if (-not $plan.uygun) { throw $plan.mesaj }
    if ($plan.app_started_yaz) { throw "Damga sahte yazılmaz." }
    if ($plan.arsivle) {
        Move-MdrmStale
        $orphan = Invoke-MdrmOrphanStop -ErlangRoot $erlangDir -EpmdPort $recordedEpmd -NodeName "mdormlab@127.0.0.1" -BasePath $baseDir
        if ($orphan) { Write-Output "Bayat kayıt arşivlendi. Laboratuvar epmd veya erl durduruldu. Yabancı epmd durdurulmadı." }
        else { Write-Output "Bayat kayıt arşivlendi. Kimse durdurulmadı." }
        return
    }
    if (-not $plan.durdur) { throw "Durdurma seçilmedi. Kimse durdurulmadı." }
    foreach ($item in @($plan.pids)) {
        $again = Get-Process -Id ([int]$item) -ErrorAction Stop
        $stamp = $again.StartTime.ToUniversalTime().ToString("o")
        if ($stamp -ne $live) { throw "Başlangıç zamanı değişti. Kimse durdurulmadı." }
        if ([int]$item -eq 3884) { throw "PID 3884 durdurulmaz." }
    }
    foreach ($item in @($plan.pids)) { Stop-Process -Id ([int]$item) -ErrorAction Stop }
    Invoke-MdrmOrphanStop -ErlangRoot $erlangDir -EpmdPort $recordedEpmd -NodeName "mdormlab@127.0.0.1" -BasePath $baseDir | Out-Null
    Remove-Item -LiteralPath $pidFile, $startedFile, $exeFile, $baseFile, (Join-Path $runDir "epmd.pid"), (Join-Path $runDir "epmd.exe"), $epmdPortFile -Force -ErrorAction SilentlyContinue
    Write-Output "Laboratuvar süreci durduruldu. Başka süreç seçilmedi."
    return
}

if ($Islem -eq "Durum") {
    $portFile = Join-Path $runDir "amqp.port"
    $pidFile = Join-Path $runDir "rabbit.pid"
    $portText = ""
    if (Test-Path -LiteralPath $portFile) { $portText = [string](Get-Content -LiteralPath $portFile | Select-Object -First 1) }
    $alive = $false
    if (Test-Path -LiteralPath $pidFile) {
        $brokerId = [int](Get-Content -LiteralPath $pidFile | Select-Object -First 1)
        $alive = [bool](Get-Process -Id $brokerId -ErrorAction SilentlyContinue)
    }
    Write-Output ("port=" + $portText)
    Write-Output ("canli=" + $alive)
    return
}
