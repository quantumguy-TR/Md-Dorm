# Yalnız bu kurulumun PID'leri. PID 3884 ve kök dışındaki süreçler durdurulmaz.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$RuntimeRoot,
    [Parameter(Mandatory = $true)][string]$PgRoot,
    [switch]$LegacyTransition,
    [switch]$IncludePostgres,
    [switch]$YerindePaket,
    [int]$PortTanigi
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$toolRoot = Get-MdrmPackageRoot
$toolFull = [IO.Path]::GetFullPath($toolRoot).TrimEnd("\")
$runtimeFull = [IO.Path]::GetFullPath($RuntimeRoot).TrimEnd("\")
$external = -not $toolFull.Equals($runtimeFull, [StringComparison]::OrdinalIgnoreCase)
$pgFull = [IO.Path]::GetFullPath($PgRoot).TrimEnd("\")
$ayniKok = $runtimeFull.Equals($pgFull, [StringComparison]::OrdinalIgnoreCase)
if ($YerindePaket -or $ayniKok -or -not $external) {
    $split = Resolve-MdrmUpgradeSplit -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot
    $external = $false
} else {
    $split = Resolve-MdrmStopRecovery -RuntimeRoot $RuntimeRoot -PgRoot $PgRoot -ToolRoot $toolRoot
}
$run = [string]$split.run_dir
$appPidFile = Join-Path $run "app.pid"
$startedFile = Join-Path $run "app.started"
$InstallRoot = [string]$split.runtime_root
if (Test-Path -LiteralPath $appPidFile) {
    $appId = [int](Get-Content -LiteralPath $appPidFile | Select-Object -First 1)
    $recorded = ""
    if (Test-Path -LiteralPath $startedFile) {
        $startedRaw = Get-Content -LiteralPath $startedFile | Select-Object -First 1
        $recorded = Get-MdrmScalarText $startedRaw
        if (-not $recorded) { throw "app.started skaler metin değil. Kimse durdurulmadı." }
    }
    $alive = Get-Process -Id $appId -ErrorAction SilentlyContinue
    $liveStart = ""
    if ($alive) { $liveStart = $alive.StartTime.ToUniversalTime().ToString("o") }
    $staleFacts = @{ pid_alive = [bool]$alive; recorded_start = [string]$recorded; live_start = $liveStart } | ConvertTo-Json -Compress
    $staleRaw = Invoke-MdrmPython -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.process_tree import plan_stale_record; from mdorm.machine_io import read_json_stdin, write_json; write_json(plan_stale_record(**read_json_stdin()))") -StdinText $staleFacts
    if ($staleRaw.ExitCode -ne 0 -or -not $staleRaw.Text) { throw "Bayat kayıt kararı okunamadı. Kimse durdurulmadı." }
    $stale = $staleRaw.Text | ConvertFrom-Json
    if ($stale.app_started_yaz) { throw "app.started sahte yazılmaz." }
    if ($stale.bayat) {
        $archive = Join-Path $run ("stale-" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $archive | Out-Null
        foreach ($file in @($appPidFile, $startedFile)) {
            if (Test-Path -LiteralPath $file) {
                Move-Item -LiteralPath $file -Destination (Join-Path $archive ([IO.Path]::GetFileName($file)))
            }
        }
    }
    if (-not $stale.bayat) {
    if (-not (Test-MdrmWindows)) {
        $cmdPath = "/proc/$appId/cmdline"
        if ($appId -gt 0 -and (Test-Path -LiteralPath $cmdPath)) {
            $cmd = ([IO.File]::ReadAllText($cmdPath)).Replace([char]0, " ")
            if ($cmd -match "mdorm\.cli") { Stop-Process -Id $appId -Force -ErrorAction SilentlyContinue }
        }
        Remove-Item -LiteralPath $appPidFile -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $startedFile -Force -ErrorAction SilentlyContinue
    } else {
    $expectedPort = $null
    $metaRoot = ""
    $launchText = ""
    $manifestPath = [string]$split.manifest
    if (Test-Path -LiteralPath $manifestPath) {
        $manifest = (Read-MdrmUtf8Text -Path $manifestPath) | ConvertFrom-Json
        if ($manifest.port) { $expectedPort = [int]$manifest.port }
        if ($manifest.kok) { $metaRoot = [string]$manifest.kok }
    }
    $launchPath = Join-Path $run "app.launch"
    if (Test-Path -LiteralPath $launchPath) {
        $launchText = Get-MdrmScalarText ([IO.File]::ReadAllText($launchPath))
        if (-not $launchText) { throw "app.launch skaler metin değil. Kimse durdurulmadı." }
    }
    $rootItem = Get-Item -LiteralPath $InstallRoot -Force
    $reparse = [bool]($rootItem.Attributes -band [IO.FileAttributes]::ReparsePoint)
    $processes = @()
    $inventoryQuery = "SELECT ProcessId, ParentProcessId, Name, ExecutablePath, CreationDate FROM Win32_Process"
    Add-Type -AssemblyName System.Management
    $inventorySearcher = New-Object System.Management.ManagementObjectSearcher($inventoryQuery)
    foreach ($mo in @($inventorySearcher.Get())) {
        $pidValue = $mo.Properties["ProcessId"].Value
        $ppidValue = $mo.Properties["ParentProcessId"].Value
        if ($null -eq $pidValue -or $null -eq $ppidValue) { continue }
        $started = ""
        $creationValue = $mo.Properties["CreationDate"].Value
        $createdRaw = ""
        if ($creationValue -is [string]) { $createdRaw = $creationValue }
        $exePath = [string]$mo.Properties["ExecutablePath"].Value
        $exeReparse = $false
        if ($exePath -and (Test-Path -LiteralPath $exePath)) {
            $exeItem = Get-Item -LiteralPath $exePath -Force
            $exeReparse = [bool]($exeItem.Attributes -band [IO.FileAttributes]::ReparsePoint)
        }
        $processes += @{ pid = [int]$pidValue; ppid = [int]$ppidValue; name = [string]$mo.Properties["Name"].Value; exe = $exePath; created = $createdRaw; command = ""; started = $started; filetime = ""; reparse = $exeReparse }
    }
    $processes = @($processes)
    foreach ($item in $processes) {
        $exeName = [IO.Path]::GetFileName([string]$item.exe)
        if ($exeName -ne "python.exe" -and [int]$item.pid -ne $appId) { continue }
        try { $item.filetime = [string](Get-Process -Id ([int]$item.pid) -ErrorAction Stop).StartTime.ToFileTimeUtc() } catch { $item.filetime = "" }
    }
    $listeners = @()
    $mdrmNative = Invoke-MdrmNative -FilePath "netstat.exe" -ArgumentList @("-ano","-p","tcp")
    if ($mdrmNative.ExitCode -ne 0) { throw "Dinleyen port listesi okunamadı. Port boş varsayılmadı." }
    foreach ($line in ($mdrmNative.Text -split "`n")) {
        if ($line -notmatch "LISTENING") { continue }
        $parts = @($line -split "\s+" | Where-Object { $_ })
        if ($parts.Length -lt 5 -or $parts[0] -ne "TCP") { continue }
        $local = [string]$parts[1]
        $colon = $local.LastIndexOf(":")
        if ($colon -lt 0) { continue }
        $address = $local.Substring(0, $colon)
        $listeners += @{ pid = [int]$parts[-1]; port = [int]$local.Substring($colon + 1); address = $address }
    }
    $scopePayload = @{ asama = "kapsam"; launcher_pid = $appId; recorded_start = $recorded; install_root = $InstallRoot; metadata_root = $metaRoot; expected_port = $expectedPort; reparse = $reparse; processes = $processes; listeners = $listeners } | ConvertTo-Json -Compress -Depth 6
    $scope = $null
    if ($external) {
        $scopeRun = $scopePayload | Invoke-MdrmPinned -ToolRoot $toolRoot -RuntimeRoot $InstallRoot -Module "mdorm.process_tree"
        if ($scopeRun.ExitCode -eq 0 -and $scopeRun.Text) { $scope = $scopeRun.Text | ConvertFrom-Json }
    } else {
        $scopeRun = Invoke-MdrmPython -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.process_tree") -StdinText $scopePayload
        if ($scopeRun.ExitCode -eq 0 -and $scopeRun.Text) { $scope = $scopeRun.Text | ConvertFrom-Json }
    }
    if ($scope -and $scope.oku) {
        foreach ($candidate in @($scope.pids)) {
            $candidateId = [int]$candidate
            $item = $null
            foreach ($row in $processes) { if ([int]$row.pid -eq $candidateId) { $item = $row } }
            if ($null -eq $item) { continue }
            if ($external) {
                $identity = @{ asama = "sorgu"; pid = $candidateId; ppid = [int]$item.ppid; exe = [string]$item.exe; created = [string]$item.created } | ConvertTo-Json -Compress
                $commandRun = $identity | Invoke-MdrmPinned -ToolRoot $toolRoot -RuntimeRoot $InstallRoot -Module "mdorm.process_tree"
                $commandExit = $commandRun.ExitCode
                $commandText = $commandRun.Text
            } else {
                $identity = @{ pid = $candidateId; ppid = [int]$item.ppid; exe = [string]$item.exe; created = [string]$item.created } | ConvertTo-Json -Compress
                $commandRun = Invoke-MdrmPython -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.process_tree import command_process_query; from mdorm.machine_io import read_json_stdin; q=command_process_query(**read_json_stdin()); sys.stdout.write(q or '')") -StdinText $identity
                $commandExit = $commandRun.ExitCode
                $commandText = $commandRun.Text
            }
            if ($commandExit -ne 0 -or -not $commandText) { continue }
            if ($commandText -notmatch "ParentProcessId = " -or $commandText -notmatch "ExecutablePath = " -or $commandText -notmatch "CreationDate = ") { throw "Kimliksiz komut sorgusu yok." }
            $commandSearcher = New-Object System.Management.ManagementObjectSearcher($commandText)
            $commandRows = @($commandSearcher.Get())
            if ($commandRows.Count -ne 1) { continue }
            $item.command = [string]$commandRows[0].Properties["CommandLine"].Value
            try { $item.filetime = [string](Get-Process -Id $candidateId -ErrorAction Stop).StartTime.ToFileTimeUtc() } catch { $item.filetime = "" }
        }
    }
    $payload = @{ launcher_pid = $appId; recorded_start = $recorded; install_root = $InstallRoot; metadata_root = $metaRoot; expected_port = $expectedPort; metadata_port = $expectedPort; reparse = $reparse; legacy_transition = [bool]$LegacyTransition; processes = $processes; listeners = $listeners }
    if ($null -ne $manifest -and $manifest.yerinde_yukseltme -eq $true) {
        $payload.manifest = @{ yerinde_yukseltme = $true; yerinde_onay = [string]$manifest.yerinde_onay; port = [int]$manifest.port; veritabani = [string]$manifest.veritabani; kok = [string]$manifest.kok; yerinde_prova_sha = [string]$manifest.yerinde_prova_sha }
    }
    if ($null -ne $manifest -and $null -ne $manifest.PSObject.Properties["pid"] -and [string]$manifest.pid -ne "") {
        if ([int]$manifest.pid -ne [int]$appId) { throw "Manifestodaki PID kayıtlı başlatıcı değil. Kimse durdurulmadı." }
        $payload.manifest_pid = [int]$manifest.pid
    }
    if ($launchText) { $payload.launch_metin = $launchText }
    if ($PSBoundParameters.ContainsKey("PortTanigi")) { $payload.port_tanigi = [int]$PortTanigi }
    $payload = $payload | ConvertTo-Json -Compress -Depth 6
    $previousEncoding = $OutputEncoding
    $planText = ""
    $planExit = 1
    try {
        $OutputEncoding = New-Object System.Text.UTF8Encoding $false
        if ($external) {
            $planRun = $payload | Invoke-MdrmPinned -ToolRoot $toolRoot -RuntimeRoot $InstallRoot -Module "mdorm.process_tree"
            $planExit = $planRun.ExitCode
            $planText = $planRun.Text
        } else {
            $planRun = Invoke-MdrmPython -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.process_tree") -StdinText $payload
            $planExit = $planRun.ExitCode
            $planText = $planRun.Text
        }
    } finally { $OutputEncoding = $previousEncoding }
    if (-not $planText) { throw "Süreç planı okunamadı. Kimse durdurulmadı." }
    $plan = $planText | ConvertFrom-Json
    if ($planExit -ne 0 -or -not $plan.uygun) {
        if ($plan.mesaj) { throw [string]$plan.mesaj }
        throw "Süreç planı okunamadı. Kimse durdurulmadı."
    }
    if ($LegacyTransition -and -not $recorded) {
        Write-Output "Legacy geçiş: app.started üretilmedi. Kanıt ikinci kez okunacak. PostgreSQL durdurulmaz."
    }
    foreach ($item in @($plan.kanit)) {
        if ([int]$item.pid -eq 3884) { throw "PID 3884 durdurulmaz." }
        $exe = [string]$item.exe
        if ($exe.Equals("C:\BPCLM", [StringComparison]::OrdinalIgnoreCase) -or $exe.StartsWith("C:\BPCLM\", [StringComparison]::OrdinalIgnoreCase)) { throw "C:\BPCLM durdurulmaz." }
        foreach ($dinleyici in @($listeners)) {
            if ([int]$dinleyici.pid -eq [int]$item.pid -and [int]$dinleyici.port -eq 8000) { throw "Port 8000 durdurulmaz." }
        }
        if (-not [string]$item.filetime) { throw "FILETIME yok. Kimse durdurulmadı." }
        $again = [string](Get-Process -Id ([int]$item.pid) -ErrorAction Stop).StartTime.ToFileTimeUtc()
        if ($again -ne [string]$item.filetime) { throw "FILETIME değişti. Kimse durdurulmadı." }
    }
    foreach ($item in @($plan.kanit)) {
        $again = [string](Get-Process -Id ([int]$item.pid) -ErrorAction Stop).StartTime.ToFileTimeUtc()
        if ($again -ne [string]$item.filetime) { throw "FILETIME değişti. Kimse durdurulmadı." }
        if ([int]$item.pid -eq 3884) { throw "PID 3884 durdurulmaz." }
        $exe = [string]$item.exe
        if ($exe.Equals("C:\BPCLM", [StringComparison]::OrdinalIgnoreCase) -or $exe.StartsWith("C:\BPCLM\", [StringComparison]::OrdinalIgnoreCase)) { throw "C:\BPCLM durdurulmaz." }
        foreach ($dinleyici in @($listeners)) {
            if ([int]$dinleyici.pid -eq [int]$item.pid -and [int]$dinleyici.port -eq 8000) { throw "Port 8000 durdurulmaz." }
        }
        Stop-Process -Id ([int]$item.pid) -ErrorAction Stop
    }
    Remove-Item -LiteralPath $appPidFile -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $startedFile -Force -ErrorAction SilentlyContinue
    }
    }
}
$pgctl = [string]$split.pg_ctl
$data = [string]$split.pgdata
if ($external) {
    $guardPayload = @{ amac = "durdur"; path = $data; root = [string]$split.pg_root; chain = @(Get-MdrmPathChain $data) } | ConvertTo-Json -Compress -Depth 6
    $guardRun = $guardPayload | Invoke-MdrmPinned -ToolRoot $toolRoot -RuntimeRoot $InstallRoot -Module "mdorm.roots" -Argument "yol"
    if ($guardRun.ExitCode -ne 0 -or -not $guardRun.Text) { throw "Yol kapısı kapandı. Runtime koduna düşülmedi." }
    $guardPlan = $guardRun.Text | ConvertFrom-Json
    if (-not $guardPlan.uygun) { throw $guardPlan.mesaj }
} else {
    Invoke-MdrmPathGuard -Path $data -Root ([string]$split.pg_root)
}
if ($IncludePostgres -and (Test-Path -LiteralPath $pgctl)) {
    $pgPrefix = [IO.Path]::GetFullPath([string]$split.pg_root).TrimEnd('\') + '\'
    if (-not ([IO.Path]::GetFullPath($pgctl).StartsWith($pgPrefix, [StringComparison]::OrdinalIgnoreCase))) {
        throw "pg_ctl PG kökünün dışında. Durdurulmadı."
    }
    $mdrmNative = Invoke-MdrmNative -FilePath $pgctl -ArgumentList @("-D",$data,"status")
    if ($mdrmNative.ExitCode -eq 0) {
        $mdrmNative = Invoke-MdrmNative -FilePath $pgctl -ArgumentList @("-D",$data,"stop","-m","fast")
        if ($mdrmNative.ExitCode -ne 0) { throw "PostgreSQL proje içi pg_ctl ile durdurulamadı. Başka süreç sonlandırılmadı." }
    }
}
if ($IncludePostgres) { Write-Output "API planı ve açık PostgreSQL durdurma anahtarı uygulandı." }
else { Write-Output "API planı bitti. PostgreSQL durdurulmadı." }
