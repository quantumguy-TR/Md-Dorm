# Ortak, süreç içi yardımcılar. Makine PATH'i, hizmet ve güvenlik duvarı değişmez.
$ErrorActionPreference = "Stop"

function Get-MdrmListeningPorts {
    $ports = New-Object System.Collections.Generic.HashSet[int]
    $raw = Invoke-MdrmNative -FilePath "netstat.exe" -ArgumentList @("-an","-p","tcp")
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Dinleyen port listesi okunamadı. Port boş varsayılmadı." }
    foreach ($line in ($raw.Text -split "`n")) {
        if ($line -notmatch "LISTENING") { continue }
        $parts = @($line -split "\s+" | Where-Object { $_ })
        if ($parts.Length -lt 2 -or $parts[0] -ne "TCP") { continue }
        $local = $parts[1]
        $colon = $local.LastIndexOf(":")
        if ($colon -lt 0) { continue }
        [void]$ports.Add([int]$local.Substring($colon + 1))
    }
    return @($ports)
}

function Get-MdrmPackageRoot {
    return (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
}

function Get-MdrmInstallPython {
    param([Parameter(Mandatory = $true)][string]$RuntimeRoot)
    $python = [IO.Path]::GetFullPath((Join-Path $RuntimeRoot ".venv\Scripts\python.exe"))
    if (-not (Test-Path -LiteralPath $python)) {
        throw "Kurulum .venv python.exe yok. Global ve kullanıcı site paketi kullanılmadı."
    }
    return $python
}

function Set-MdrmInstallPython {
    param([Parameter(Mandatory = $true)][string]$RuntimeRoot)
    $script:MdrmInstallPython = Get-MdrmInstallPython -RuntimeRoot $RuntimeRoot
    $env:PYTHONNOUSERSITE = "1"
}

function Get-MdrmChosenPython {
    if (-not $script:MdrmInstallPython -or -not (Test-Path -LiteralPath $script:MdrmInstallPython)) {
        throw "Kurulum .venv python.exe seçilmedi. Global py kullanılmadı."
    }
    return [string]$script:MdrmInstallPython
}

function ConvertTo-MdrmCommandLine {
    param([string[]]$ArgumentList)
    # Windows PowerShell 5.1 .NET Framework ArgumentList dizisini boşluktan böler.
    # CommandLineToArgvW kaçışı: boşluk ve tırnak tırnaklanır, sondaki ters bölü ikiye katlanır.
    $parts = @()
    foreach ($arg in @($ArgumentList)) {
        $text = [string]$arg
        if ($text.Length -gt 0 -and $text.IndexOfAny(" `"`t".ToCharArray()) -lt 0) {
            $parts += $text
            continue
        }
        $sb = '"'
        $slashes = 0
        foreach ($ch in $text.ToCharArray()) {
            if ($ch -eq '\') { $slashes++; continue }
            if ($ch -eq '"') {
                $sb += ('\' * (($slashes * 2) + 1)) + '"'
                $slashes = 0
                continue
            }
            if ($slashes -gt 0) { $sb += ('\' * $slashes); $slashes = 0 }
            $sb += $ch
        }
        if ($slashes -gt 0) { $sb += ('\' * ($slashes * 2)) }
        $sb += '"'
        $parts += $sb
    }
    return ($parts -join ' ')
}

function Resolve-MdrmNativePath {
    param([Parameter(Mandatory = $true)][string]$FilePath)
    # Çıplak ad PATH ve, Windows'ta, System32 ile çözülür. Çalışma dizini aday değildir.
    # Yol ayırıcısı varsa yalnız LiteralPath. PostgreSQL araçları paket içi tam yol ister.
    $name = ([string]$FilePath).Trim()
    if ([string]::IsNullOrWhiteSpace($name)) { throw "Yerel komut yok. Ad boş. Çalışma dizini aday sayılmadı." }
    if ($name.StartsWith("./") -or $name.StartsWith(".\") -or $name.StartsWith("../") -or $name.StartsWith("..\") -or $name -eq "." -or $name -eq "..") {
        throw "Yerel komut yok. Göreli ad reddedildi. Çalışma dizini aday sayılmadı."
    }
    $leaf = [IO.Path]::GetFileName($name)
    $barePg = @("psql", "psql.exe", "pg_dump", "pg_dump.exe", "pg_restore", "pg_restore.exe", "pg_ctl", "pg_ctl.exe", "initdb", "initdb.exe")
    $hasSep = $name.IndexOf('\') -ge 0 -or $name.IndexOf('/') -ge 0
    $rooted = $name.StartsWith("\\") -or $name.StartsWith("/") -or ($name.Length -ge 3 -and $name.Substring(1, 1) -eq ":" -and ($name.Substring(2, 1) -eq "\" -or $name.Substring(2, 1) -eq "/"))
    if (-not $hasSep -and ($barePg -contains $leaf.ToLowerInvariant())) {
        throw "Yerel komut yok. PostgreSQL aracı çıplak adla aranmaz. Paket içi tam yol gerekir. Çalışma dizini aday sayılmadı."
    }
    if ($hasSep -and -not $rooted) { throw "Yerel komut yok. Göreli ad reddedildi. Çalışma dizini aday sayılmadı." }
    if ($hasSep) {
        if (-not (Test-Path -LiteralPath $name -PathType Leaf)) { throw "Yerel komut yok. Verilen yol bulunamadı. PATH aranmadı." }
        return [IO.Path]::GetFullPath($name)
    }
    if ((Test-MdrmWindows) -and $env:SystemRoot) {
        $system32 = Join-Path (Join-Path $env:SystemRoot "System32") $name
        if (Test-Path -LiteralPath $system32 -PathType Leaf) { return [IO.Path]::GetFullPath($system32) }
        if ($name.IndexOf('.') -lt 0) {
            $system32Exe = $system32 + ".exe"
            if (Test-Path -LiteralPath $system32Exe -PathType Leaf) { return [IO.Path]::GetFullPath($system32Exe) }
        }
    }
    $blocked = New-Object System.Collections.Generic.List[string]
    try { [void]$blocked.Add([IO.Path]::GetFullPath([IO.Directory]::GetCurrentDirectory()).TrimEnd('\', '/')) } catch { }
    try { [void]$blocked.Add([IO.Path]::GetFullPath((Get-Location -PSProvider FileSystem).ProviderPath).TrimEnd('\', '/')) } catch { }
    $names = @($name)
    if ((Test-MdrmWindows) -and $name.IndexOf(".") -lt 0) {
        $exts = $env:PATHEXT
        if (-not $exts) { $exts = ".COM;.EXE;.BAT;.CMD" }
        foreach ($ext in @($exts -split ";")) {
            if ($ext) { $names += ($name + $ext) }
        }
    }
    $sep = [string][IO.Path]::PathSeparator
    foreach ($entry in @([string]$env:PATH -split [regex]::Escape($sep))) {
        $item = $entry.Trim().Trim('"')
        if (-not $item) { continue }
        $entryRooted = $item.StartsWith("\\") -or $item.StartsWith("/") -or ($item.Length -ge 3 -and $item.Substring(1, 1) -eq ":" -and ($item.Substring(2, 1) -eq "\" -or $item.Substring(2, 1) -eq "/"))
        if (-not $entryRooted) { continue }
        $dirFull = ""
        try { $dirFull = [IO.Path]::GetFullPath($item).TrimEnd('\', '/') } catch { continue }
        $skipDir = $false
        foreach ($ban in $blocked) {
            if ($dirFull.Equals($ban, [StringComparison]::OrdinalIgnoreCase)) { $skipDir = $true }
        }
        if ($skipDir) { continue }
        foreach ($one in $names) {
            $candidate = Join-Path $dirFull $one
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { return [IO.Path]::GetFullPath($candidate) }
        }
    }
    throw "Yerel komut yok. '$name' bulunamadı. Çalışma dizini aday sayılmadı."
}

function Start-MdrmStdinProcess {
    param(
        [Parameter(Mandatory = $true)]$StartInfo,
        [AllowNull()][byte[]]$StdinBytes,
        [scriptblock]$Hazir
    )
    # Tek stdin kapisi. Ham bayt yazar. Metin yazicisi ve oturumun giris kodlamasi kullanilmaz.
    $utf8 = [System.Text.UTF8Encoding]::new($false)
    if ($utf8.GetPreamble().Length -ne 0) { throw "UTF-8 kodlamasi BOM yaziyor. Stdin yazilmadi." }
    $oncekiGiris = [Console]::InputEncoding
    [Console]::InputEncoding = $utf8
    $StartInfo.UseShellExecute = $false
    $StartInfo.RedirectStandardInput = $true
    $StartInfo.RedirectStandardOutput = $true
    $StartInfo.RedirectStandardError = $true
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $StartInfo
    try {
        if (-not $proc.Start()) { throw "Yerel komut acilmadi. Stdin yazilmadi." }
        if ($Hazir) { & $Hazir $proc }
        $akim = $proc.StandardInput.BaseStream
        if ($null -ne $StdinBytes -and $StdinBytes.Length -gt 0) { $akim.Write($StdinBytes, 0, $StdinBytes.Length) }
        $akim.Flush()
        [void]$akim.Close()
    } finally {
        [Console]::InputEncoding = $oncekiGiris
    }
    return $proc
}

function Invoke-MdrmNative {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$ArgumentList = @(),
        [AllowEmptyString()][string]$StdinText = "",
        [string]$LogPath = "",
        [int]$TimeoutSec = 600,
        [hashtable]$ChildEnvironment = @{},
        [string]$WorkingDirectory = ""
    )
    # PS 5.1'de ErrorAction Stop, yerel stderr'i NativeCommandError yapar. Başarı yalnız ExitCode'dur.
    # Eski yerel çıkış kodu okunmaz. Başarı ve düşüş dönüş nesnesindedir.
    # Start-Process yeni pencere parametresi Redirect ile 5.1'de birlikte kullanılamaz; süreç doğrudan açılır.
    # WorkingDirectory boşsa süreç çalışma dizini değişmez. Kurulum kökü varsayılan değildir.
    if (Get-Variable -Name PSNativeCommandUseErrorActionPreference -Scope Global -ErrorAction SilentlyContinue) {
        $global:PSNativeCommandUseErrorActionPreference = $false
    }
    $resolved = Resolve-MdrmNativePath -FilePath $FilePath
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $resolved
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    if ($WorkingDirectory) {
        $wd = [IO.Path]::GetFullPath($WorkingDirectory)
        if (-not (Test-Path -LiteralPath $wd -PathType Container)) { throw "Calisma dizini yok. Yerel komut acilmadi." }
        $psi.WorkingDirectory = $wd
    }
    if ($psi.PSObject.Properties.Name -contains "ArgumentList") {
        foreach ($arg in @($ArgumentList)) { [void]$psi.ArgumentList.Add([string]$arg) }
    } else {
        $psi.Arguments = ConvertTo-MdrmCommandLine -ArgumentList $ArgumentList
    }
    foreach ($envName in @($ChildEnvironment.Keys)) {
        $ad = [string]$envName
        $deger = [string]$ChildEnvironment[$envName]
        $psi.EnvironmentVariables[$ad] = $deger
    }
    if (-not $psi.EnvironmentVariables.ContainsKey("PYTHONDONTWRITEBYTECODE")) {
        $psi.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"] = "1"
    }
    $utf8 = [System.Text.UTF8Encoding]::new($false)
    $okuma = @{}
    $proc = Start-MdrmStdinProcess -StartInfo $psi -StdinBytes ($utf8.GetBytes([string]$StdinText)) -Hazir {
        param($p)
        $okuma.OutReader = New-Object System.IO.StreamReader($p.StandardOutput.BaseStream, $utf8)
        $okuma.ErrReader = New-Object System.IO.StreamReader($p.StandardError.BaseStream, $utf8)
        $okuma.Out = $okuma.OutReader.ReadToEndAsync()
        $okuma.Err = $okuma.ErrReader.ReadToEndAsync()
    }
    $outAsync = $okuma.Out
    $errAsync = $okuma.Err
    $job = [IntPtr]::Zero
    if ($TimeoutSec -gt 0) { $job = Start-MdrmOwnedJob -Proc $proc }
    if ($TimeoutSec -gt 0) {
        $bitti = $proc.WaitForExit([int]($TimeoutSec * 1000))
        if (-not $bitti) {
            Stop-MdrmOwnedProcess -Proc $proc -Job $job
            if ($LogPath) { [void][IO.File]::AppendAllText($LogPath, "KALDI. Zaman asimi.`n", $utf8) }
            throw "KALDI. Zaman aşımı. Alt süreç kapatıldı. Stdin beklenmedi."
        }
    } else {
        [void]$proc.WaitForExit()
    }
    if ($job -ne [IntPtr]::Zero) {
        try { [void][MdrmIs]::CloseHandle($job) } catch { }
    }
    $stdout = ""
    $stderr = ""
    try { $stdout = [string]$outAsync.Result } catch { $stdout = "" }
    try { $stderr = [string]$errAsync.Result } catch { $stderr = "" }
    $cikis = [int]$proc.ExitCode
    if ($stderr) {
        [Console]::Error.Write($stderr)
        if ($LogPath) { [void][IO.File]::AppendAllText($LogPath, $stderr, $utf8) }
    }
    $text = ""
    if ($stdout) {
        $lines = @($stdout -split "`r?`n")
        if ($lines.Length -gt 0 -and $lines[-1] -eq "") {
            if ($lines.Length -eq 1) { $lines = @() }
            else { $lines = $lines[0..($lines.Length - 2)] }
        }
        if ($lines.Length -gt 0) { $text = [string]($lines -join "`n") }
    }
    $sonuc = New-Object psobject -Property @{ ExitCode = $cikis; Text = $text; Stderr = $stderr }
    [void]($sonuc | Add-Member -MemberType ScriptMethod -Name ToString -Value { return [string]$this.Text } -Force)
    return $sonuc
}

function Invoke-MdrmPython {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$ArgumentList = @(),
        [AllowEmptyString()][string]$StdinText = "",
        [string]$WorkingDirectory = "",
        [hashtable]$Ortam = @{}
    )
    $ortamKopya = @{}
    foreach ($anahtar in @($Ortam.Keys)) { $ortamKopya[$anahtar] = [string]$Ortam[$anahtar] }
    if (-not $ortamKopya.ContainsKey("PYTHONPATH")) { $ortamKopya["PYTHONPATH"] = Get-MdrmPackageRoot }
    return Invoke-MdrmNative -FilePath $FilePath -ArgumentList $ArgumentList -StdinText $StdinText -WorkingDirectory $WorkingDirectory -ChildEnvironment $ortamKopya
}

function Invoke-MdrmServiceStart {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$ArgumentList = @(),
        [int]$TimeoutSec = 60
    )
    # pg_ctl start boruyu postgres çocuğuna bırakır. ReadToEnd o boru kapanmadan bitmez.
    # Bu yol stdout, stderr ve stdin yönlendirmez. Günlük pg_ctl -l dosyasındadır.
    $resolved = Resolve-MdrmNativePath -FilePath $FilePath
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $resolved
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $false
    $psi.RedirectStandardError = $false
    if ($psi.PSObject.Properties.Name -contains "ArgumentList") {
        foreach ($arg in @($ArgumentList)) { [void]$psi.ArgumentList.Add([string]$arg) }
    } else {
        $psi.Arguments = ConvertTo-MdrmCommandLine -ArgumentList $ArgumentList
    }
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    if (-not $proc.Start()) { throw "Sunucu başlatıcısı açılmadı. Boru açılmadı." }
    $bitti = $proc.WaitForExit([int]($TimeoutSec * 1000))
    if (-not $bitti) {
        try { $proc.Kill() } catch { }
        throw "Sunucu başlatıcısı zaman aşımına düştü. Boru beklenmedi."
    }
    return (New-Object psobject -Property @{ ExitCode = [int]$proc.ExitCode; Text = "" })
}

function Wait-MdrmPgReady {
    param(
        [Parameter(Mandatory = $true)][string]$PgIsReady,
        [Parameter(Mandatory = $true)][int]$Port,
        [int]$TimeoutSec = 60
    )
    $son = (Get-Date).AddSeconds($TimeoutSec)
    do {
        $hazir = Invoke-MdrmNative -FilePath $PgIsReady -ArgumentList @("-h", "127.0.0.1", "-p", [string]$Port, "-q")
        if ($hazir.ExitCode -eq 0) { return }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $son)
    throw "PostgreSQL hazır değil. Roller ve ortam yazılmadı."
}

function Test-MdrmWindows {
    $var = Get-Variable -Name IsWindows -ErrorAction SilentlyContinue
    if ($null -ne $var) { return [bool]$var.Value }
    return $env:OS -eq "Windows_NT"
}

function Initialize-MdrmJobType {
    if (-not (Test-MdrmWindows)) { return }
    if ("MdrmIs" -as [type]) { return }
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class MdrmIs {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern IntPtr CreateJobObject(IntPtr lpJobAttributes, string lpName);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool AssignProcessToJobObject(IntPtr hJob, IntPtr hProcess);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool TerminateJobObject(IntPtr hJob, uint uExitCode);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool CloseHandle(IntPtr hObject);
}
"@
}

function Start-MdrmOwnedJob {
    param($Proc)
    if (-not (Test-MdrmWindows) -or $null -eq $Proc) { return [IntPtr]::Zero }
    try { Initialize-MdrmJobType } catch { return [IntPtr]::Zero }
    try { $job = [MdrmIs]::CreateJobObject([IntPtr]::Zero, $null) } catch { return [IntPtr]::Zero }
    if ($job -eq [IntPtr]::Zero) { return [IntPtr]::Zero }
    if (-not [MdrmIs]::AssignProcessToJobObject($job, $Proc.Handle)) {
        [void][MdrmIs]::CloseHandle($job)
        return [IntPtr]::Zero
    }
    return $job
}

function Stop-MdrmChildTree {
    param([int]$ProcessId)
    if ($ProcessId -le 4) { return }
    $seen = @{}
    $order = New-Object System.Collections.Generic.List[int]
    $queue = New-Object System.Collections.Generic.Queue[int]
    $queue.Enqueue($ProcessId)
    while ($queue.Count -gt 0 -and $order.Count -lt 64) {
        $id = $queue.Dequeue()
        if ($seen.ContainsKey([string]$id)) { continue }
        $seen[[string]$id] = $true
        [void]$order.Add($id)
        if (-not (Test-MdrmWindows)) { continue }
        $kids = @()
        try { $kids = @(Get-CimInstance -ClassName Win32_Process -Filter "ParentProcessId = $id" -ErrorAction Stop) } catch { $kids = @() }
        foreach ($kid in $kids) {
            $child = 0
            try { $child = [int]$kid.ProcessId } catch { $child = 0 }
            if ($child -gt 4) { $queue.Enqueue($child) }
        }
    }
    for ($i = $order.Count - 1; $i -ge 0; $i--) {
        try { Stop-Process -Id $order[$i] -Force -ErrorAction SilentlyContinue } catch { }
    }
}

function Stop-MdrmOwnedProcess {
    param($Proc, $Job)
    if ($Job -and $Job -ne [IntPtr]::Zero) {
        [void][MdrmIs]::TerminateJobObject($Job, 1)
        [void][MdrmIs]::CloseHandle($Job)
        return
    }
    if ($null -eq $Proc) { return }
    $id = 0
    try { $id = [int]$Proc.Id } catch { $id = 0 }
    if (Test-MdrmWindows) { Stop-MdrmChildTree -ProcessId $id }
    try { [void]$Proc.Kill($true) } catch { try { [void]$Proc.Kill() } catch { } }
}

function Invoke-MdrmSureli {
    param(
        [Parameter(Mandatory = $true)][scriptblock]$Script,
        [object[]]$ArgumentList = @(),
        [int]$TimeoutSec = 8,
        [Parameter(Mandatory = $true)][string]$Kod
    )
    $ps = [powershell]::Create()
    [void]$ps.AddScript($Script)
    foreach ($arg in @($ArgumentList)) { [void]$ps.AddArgument($arg) }
    $async = $ps.BeginInvoke()
    $bitti = $async.AsyncWaitHandle.WaitOne(([Math]::Max(1, $TimeoutSec) * 1000))
    if (-not $bitti) {
        [void]$ps.Stop()
        $ps.Dispose()
        throw "YAZMA_SURE. $Kod zaman aşımı. Yazılmadı."
    }
    try { $null = $ps.EndInvoke($async) } catch {
        $msg = [string]$_.Exception.Message
        $ps.Dispose()
        throw "YAZMA_HATA. $Kod $msg"
    }
    if ($ps.HadErrors -and $ps.Streams.Error.Count -gt 0) {
        $msg = [string]$ps.Streams.Error[0].Exception.Message
        $ps.Dispose()
        throw "YAZMA_HATA. $Kod $msg"
    }
    $ps.Dispose()
}

function Write-MdrmAtomicText {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$Text,
        [int]$TimeoutSec = 8
    )
    $full = [IO.Path]::GetFullPath($Path)
    $parent = [IO.Path]::GetDirectoryName($full)
    if (-not $parent) { throw "YAZMA_YOL. JSON yolu yok. Yazılmadı." }
    if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    Test-MdrmReparseChain -Path $parent -Mesaj "JSON üst yolu yeniden ayrıştırma noktası. Yazılmadı."
    if (Test-Path -LiteralPath $full) {
        Test-MdrmReparseChain -Path $full -Mesaj "JSON dosyası yeniden ayrıştırma noktası. Yazılmadı."
    }
    $tmp = $full + "." + [guid]::NewGuid().ToString("N") + ".yeni"
    $bak = $full + "." + [guid]::NewGuid().ToString("N") + ".eski"
    Invoke-MdrmSureli -TimeoutSec $TimeoutSec -Kod "GECICI" -Script {
        param($hedef, $govde)
        $utf8 = New-Object System.Text.UTF8Encoding $false
        [void][IO.File]::WriteAllText($hedef, $govde, $utf8)
    } -ArgumentList @($tmp, $Text)
    if (-not (Test-Path -LiteralPath $full)) {
        Invoke-MdrmSureli -TimeoutSec $TimeoutSec -Kod "TASI" -Script {
            param($kaynak, $hedef)
            [void][IO.File]::Move($kaynak, $hedef)
        } -ArgumentList @($tmp, $full)
        return
    }
    $item = Get-Item -LiteralPath $full -Force
    if ($item.IsReadOnly) { $item.IsReadOnly = $false }
    $son = ""
    foreach ($deneme in 1, 2, 3) {
        try {
            Invoke-MdrmSureli -TimeoutSec $TimeoutSec -Kod "REPLACE" -Script {
                param($kaynak, $hedef, $yedek)
                if ([string]::IsNullOrWhiteSpace([string]$yedek)) { throw "Yedek yolu boş. Replace çağrılmadı." }
                [void][IO.File]::Replace($kaynak, $hedef, $yedek)
            } -ArgumentList @($tmp, $full, $bak)
            if (Test-Path -LiteralPath $bak) { Remove-Item -LiteralPath $bak -Force -ErrorAction SilentlyContinue }
            return
        } catch {
            $son = [string]$_.Exception.Message
            Start-Sleep -Milliseconds (150 * $deneme)
        }
    }
    try {
        $tam = $full + "." + [guid]::NewGuid().ToString("N") + ".tam"
        Invoke-MdrmSureli -TimeoutSec $TimeoutSec -Kod "KOPYA" -Script {
            param($kaynak, $tam, $hedef, $yedek)
            [void][IO.File]::Copy($kaynak, $tam, $true)
            $a = [IO.File]::ReadAllBytes($kaynak)
            $b = [IO.File]::ReadAllBytes($tam)
            if ($a.Length -ne $b.Length) { throw "YAZMA_KILIT. Kopya doğrulanmadı. Yarım dosya bırakılmadı." }
            for ($i = 0; $i -lt $a.Length; $i++) {
                if ($a[$i] -ne $b[$i]) { throw "YAZMA_KILIT. Kopya doğrulanmadı. Yarım dosya bırakılmadı." }
            }
            if (Test-Path -LiteralPath $hedef) {
                [void][IO.File]::Replace($tam, $hedef, $yedek)
            } else {
                [void][IO.File]::Move($tam, $hedef)
            }
            if (Test-Path -LiteralPath $kaynak) { Remove-Item -LiteralPath $kaynak -Force }
            if (Test-Path -LiteralPath $yedek) { Remove-Item -LiteralPath $yedek -Force }
        } -ArgumentList @($tmp, $tam, $full, $bak)
        if (Test-Path -LiteralPath $bak) { Remove-Item -LiteralPath $bak -Force -ErrorAction SilentlyContinue }
        return
    } catch {
        $son = [string]$_.Exception.Message
    }
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue }
    throw "YAZMA_KILIT. Atomik yazım olmadı. $son"
}

function Get-MdrmBackupKeyPlan {
    if (-not $env:USERPROFILE) { throw "USERPROFILE yok. Anahtar yolu yazılmadı." }
    $raw = @{ profile = [string]$env:USERPROFILE } | ConvertTo-Json -Compress
    $planRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.backupkey import plan_backup_key; from mdorm.machine_io import read_json_stdin, write_json; write_json(plan_backup_key(read_json_stdin()['profile']))") -StdinText $raw -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($planRaw.ExitCode -ne 0 -or -not $planRaw.Text) { throw "Anahtar yolu hesaplanamadı. Değer yazdırılmadı." }
    $plan = $planRaw.Text | ConvertFrom-Json
    if (-not $plan.uygun) { throw $plan.mesaj }
    return $plan
}

function Protect-MdrmBackupKey {
    if (-not $env:MDORM_BACKUP_KEY) { return }
    $plan = Get-MdrmBackupKeyPlan
    $dir = Split-Path -Parent ([string]$plan.yol)
    if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
    if (Test-Path -LiteralPath ([string]$plan.yol)) { return }
    $hex = [string]$env:MDORM_BACKUP_KEY
    if ($hex.Length -ne 64 -or $hex -notmatch '^[0-9a-fA-F]{64}$') { throw "Yedek anahtarı 32 bayt değil. Yazılmadı." }
    $bytes = New-Object byte[] 32
    for ($i = 0; $i -lt 32; $i++) { $bytes[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16) }
    [void][IO.File]::WriteAllBytes([string]$plan.yol, $bytes)
    Protect-MdrmPrivateFile -Path ([string]$plan.yol)
}

function Test-MdrmReparseChain {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [string]$Mesaj = "Yeniden ayrıştırma noktası var. İçerik okunmadı."
    )
    if (-not (Test-Path -LiteralPath $Path)) { throw "Yol yok. İçerik okunmadı." }
    $cursor = [IO.Path]::GetFullPath($Path).TrimEnd('\')
    while ($cursor) {
        if (Test-Path -LiteralPath $cursor) {
            $attrs = [IO.File]::GetAttributes($cursor)
            if (($attrs -band [IO.FileAttributes]::ReparsePoint) -ne 0) { throw $Mesaj }
        }
        $parent = [IO.Path]::GetDirectoryName($cursor)
        if (-not $parent -or $parent -eq $cursor) { break }
        $cursor = $parent
    }
}

function Read-MdrmUtf8Text {
    param([Parameter(Mandatory = $true)][string]$Path)
    $reader = New-Object System.IO.StreamReader($Path, $true)
    try { return $reader.ReadToEnd() } finally { [void]$reader.Close() }
}

function Get-MdrmSirOzet {
    param(
        [Parameter(Mandatory = $true)][string]$Kok,
        [string]$Python = ""
    )
    if (-not $Python) { $Python = Get-MdrmChosenPython }
    $kod = "import hashlib,sys; from pathlib import Path; kok=Path(sys.argv[1])/'sir'; satir=[]
if kok.is_dir():
  for dosya in sorted(yol for yol in kok.rglob('*') if yol.is_file()):
    satir.append(str(dosya.relative_to(kok)).replace(chr(92),'/')+' '+hashlib.sha256(dosya.read_bytes()).hexdigest()+' '+str(dosya.stat().st_mtime_ns))
sys.stdout.write(chr(10).join(satir))"
    $raw = Invoke-MdrmNative -FilePath $Python -ArgumentList @("-s", "-c", $kod, $Kok) -TimeoutSec 30
    if ($raw.ExitCode -ne 0) { throw "Canli sir ozeti okunamadi. Prova durdu." }
    return [string]$raw.Text
}

function Protect-MdrmPrivateFile {
    param([Parameter(Mandatory = $true)][string]$Path)
    $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/grant", "${user}:(F)")
    if ($mdrmNative.ExitCode -ne 0) { throw "Sahip okuma ACL'i değiştirilemedi. icacls çıkış $mdrmNative.ExitCode. İçerik okunmadı." }
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/inheritance:r")
    if ($mdrmNative.ExitCode -ne 0) { throw "Devralınan ACL kapatılamadı. icacls çıkış $mdrmNative.ExitCode. İçerik okunmadı." }
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/grant:r", "*S-1-5-18:(R)", "*S-1-5-32-544:(R)", "${user}:(R)")
    if ($mdrmNative.ExitCode -ne 0) { throw "Sır dosyasının erişim listesi yazılamadı. icacls çıkış $mdrmNative.ExitCode. İçerik okunmadı." }
    $kaldir = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/remove", "*S-1-1-0", "*S-1-5-32-545", "*S-1-5-11")
    if ($null -eq $kaldir.ExitCode) { throw "Sır dosyasının fazla izni denetlenemedi. İçerik okunmadı." }
    $kimlik = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $userSid = [string]$kimlik.User.Value
    try {
        $liste = [IO.File]::GetAccessControl($Path, 'Access')
        $izinli = @("S-1-5-18", "S-1-5-32-544", $userSid)
        foreach ($kural in @($liste.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]))) {
            $sid = [string]$kural.IdentityReference.Value
            if ($izinli -notcontains $sid) {
                [void]$liste.RemoveAccessRule($kural)
            }
        }
        [void]$liste.SetAccessRuleProtection($true, $false)
        [void][IO.File]::SetAccessControl($Path, $liste)
    } catch {
        throw "Sır dosyasının erişim listesi yazılamadı. İçerik okunmadı."
    }
    try {
        $sahip = [IO.File]::GetAccessControl($Path, 'Owner')
        $simdi = [string]$sahip.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
        if ($simdi -ne $userSid) {
            [void]$sahip.SetOwner($kimlik.User)
            [void][IO.File]::SetAccessControl($Path, $sahip)
        }
    } catch {
        # Sahip zaten bu oturum olabilir. Denetim listesi (SACL) yazılmaz; SeSecurityPrivilege gerekmez.
    }
    $dogrula = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import sys; from pathlib import Path; from mdorm.dosya_acl import access_is_private; sys.exit(0 if access_is_private(Path(sys.argv[1])) else 1)", $Path) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($dogrula.ExitCode -ne 0) { throw "Sır dosyasının ACL'i doğrulanmadı. İçerik okunmadı." }
}

function Read-MdrmKeyBytes {
    param([string]$Path, [switch]$Ham)
    if ([string]::IsNullOrWhiteSpace($Path)) { throw "Anahtar dosyası açık verilmedi. Örtük yol seçilmedi. Değer yazdırılmadı." }
    $hedef = $Path
    if (-not (Test-Path -LiteralPath $hedef)) { throw "Anahtar dosyası yok. Değer yazdırılmadı." }
    Test-MdrmReparseChain -Path $hedef
    if (-not (Test-MdrmWindows)) {
        $mode = [IO.File]::GetUnixFileMode($hedef)
        $acik = [IO.UnixFileMode]::GroupRead -bor [IO.UnixFileMode]::GroupWrite -bor [IO.UnixFileMode]::OtherRead -bor [IO.UnixFileMode]::OtherWrite
        if (($mode -band $acik) -ne 0) { throw "Anahtar dosyası başkasına açık. Değer yazdırılmadı." }
        $anahtarGovde = [IO.File]::ReadAllBytes($hedef)
        if ($Ham) { return ,$anahtarGovde }
        $coz = Invoke-MdrmByteProcess -Arguments "-m mdorm.backupcrypto coz" -Stdin $anahtarGovde -TimeoutSec 30
        if ($null -eq $coz -or $coz.Length -ne 32) { throw "Yedek anahtarı 32 bayt ya da 64 hex karakter değil. Değer yazdırılmadı." }
        return ,$coz
    }
    $acl = Get-Acl -LiteralPath $hedef
    $owner = $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
    $current = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $aces = @()
    foreach ($rule in $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])) {
        $aces += @{ sid = [string]$rule.IdentityReference.Value; allow = ($rule.AccessControlType.ToString() -eq "Allow"); rights = $rule.FileSystemRights.ToString(); inherited = [bool]$rule.IsInherited }
    }
    $facts = @{ owner_sid = $owner; current_sid = $current; aces = $aces } | ConvertTo-Json -Compress -Depth 5
    $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.backupkey","acl") -StdinText $facts -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($raw.ExitCode -eq 3) { throw "Bagimlilik yok: cryptography. Kurulum .venv icinde yok. Global Python kullanilmadi." }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Anahtar ACL kararı kapandı. py çıkış $raw.ExitCode. Değer yazdırılmadı." }
    $karar = $raw.Text | ConvertFrom-Json
    if (-not $karar.uygun) { throw $karar.mesaj }
    $anahtarGovde = [IO.File]::ReadAllBytes($hedef)
    if ($Ham) { return ,$anahtarGovde }
    $coz = Invoke-MdrmByteProcess -Arguments "-m mdorm.backupcrypto coz" -Stdin $anahtarGovde -TimeoutSec 30
    if ($null -eq $coz -or $coz.Length -ne 32) { throw "Yedek anahtarı 32 bayt ya da 64 hex karakter değil. Değer yazdırılmadı." }
    return ,$coz
}

function Invoke-MdrmByteProcess {
    param(
        [Parameter(Mandatory = $true)][string]$Arguments,
        [Parameter(Mandatory = $true)][byte[]]$Stdin,
        [int]$TimeoutSec = 30
    )
    $python = Get-MdrmChosenPython
    $arg = $Arguments
    if ($arg.StartsWith("-3.12 ")) { $arg = $arg.Substring(6).Trim() }
    if (-not $arg.StartsWith("-s ") -and $arg -ne "-s") { $arg = "-s " + $arg }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $python
    $psi.Arguments = $arg
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    [void]$psi.EnvironmentVariables.Remove("MDORM_BACKUP_KEY")
    [void]$psi.EnvironmentVariables.Remove("MDORM_BACKUP_IN")
    [void]$psi.EnvironmentVariables.Remove("MDORM_BACKUP_OUT")
    $psi.EnvironmentVariables["PYTHONPATH"] = (Get-MdrmPackageRoot)
    $psi.EnvironmentVariables["PYTHONNOUSERSITE"] = "1"
    $proc = Start-MdrmStdinProcess -StartInfo $psi -StdinBytes $Stdin
    $is = Start-MdrmOwnedJob -Proc $proc
    $errReader = New-Object System.IO.StreamReader($proc.StandardError.BaseStream)
    $errAsync = $errReader.ReadToEndAsync()
    $bellek = New-Object System.IO.MemoryStream
    $kopya = $proc.StandardOutput.BaseStream.CopyToAsync($bellek)
    $bitti = $proc.WaitForExit([int]($TimeoutSec * 1000))
    if (-not $bitti) {
        Stop-MdrmOwnedProcess -Proc $proc -Job $is
        throw "KALDI. Zaman aşımı. Anahtar süreci kapatıldı. Stdin beklenmedi."
    }
    [void]$proc.WaitForExit()
    try { [void]$kopya.Wait(5000) } catch { }
    $stderr = ""
    try { $stderr = [string]$errAsync.Result } catch { $stderr = "" }
    $cikis = [int]$proc.ExitCode
    if ($stderr -match "Bagimlilik yok: cryptography" -or $cikis -eq 3) {
        throw "Bagimlilik yok: cryptography. Kurulum .venv icinde yok. Global Python kullanilmadi."
    }
    if ($cikis -ne 0) { throw "Yedek anahtarı 32 bayt ya da 64 hex karakter değil. Değer yazdırılmadı." }
    return ,$bellek.ToArray()
}

function Invoke-MdrmKeyProcess {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)][string]$Arguments,
        [Parameter(Mandatory = $true)][byte[]]$Key,
        [byte[]]$Body,
        [int]$TimeoutSec = 30
    )
    if ($null -eq $Key -or $Key.Length -ne 32) { throw "Yedek anahtarı 32 bayt değil. Değer yazdırılmadı." }
    $python = Get-MdrmChosenPython
    if ([IO.Path]::GetFullPath($Executable) -ne [IO.Path]::GetFullPath($python)) {
        throw "Python kurulum .venv değil. Global Python kullanılmadı."
    }
    $arg = $Arguments
    if ($arg.StartsWith("-3.12 ")) { $arg = $arg.Substring(6).Trim() }
    if (-not $arg.StartsWith("-s ") -and $arg -ne "-s") { $arg = "-s " + $arg }
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $python
    $psi.Arguments = $arg
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    [void]$psi.EnvironmentVariables.Remove("MDORM_BACKUP_KEY")
    $psi.EnvironmentVariables["PYTHONPATH"] = (Get-MdrmPackageRoot)
    $psi.EnvironmentVariables["PYTHONNOUSERSITE"] = "1"
    if ($Arguments -match "mdorm\.backupcrypto") {
        if ($env:MDORM_BACKUP_IN) { $psi.EnvironmentVariables["MDORM_BACKUP_IN"] = [string]$env:MDORM_BACKUP_IN }
        if ($env:MDORM_BACKUP_OUT) { $psi.EnvironmentVariables["MDORM_BACKUP_OUT"] = [string]$env:MDORM_BACKUP_OUT }
    } else {
        [void]$psi.EnvironmentVariables.Remove("MDORM_BACKUP_IN")
        [void]$psi.EnvironmentVariables.Remove("MDORM_BACKUP_OUT")
    }
    $govdeUzun = 0
    if ($null -ne $Body) { $govdeUzun = $Body.Length }
    $girdi = New-Object byte[] ($Key.Length + $govdeUzun)
    [System.Buffer]::BlockCopy($Key, 0, $girdi, 0, $Key.Length)
    if ($govdeUzun -gt 0) { [System.Buffer]::BlockCopy($Body, 0, $girdi, $Key.Length, $govdeUzun) }
    $proc = Start-MdrmStdinProcess -StartInfo $psi -StdinBytes $girdi
    $is = Start-MdrmOwnedJob -Proc $proc
    $utf8 = New-Object System.Text.UTF8Encoding $false
    $outReader = New-Object System.IO.StreamReader($proc.StandardOutput.BaseStream, $utf8)
    $errReader = New-Object System.IO.StreamReader($proc.StandardError.BaseStream, $utf8)
    $outAsync = $outReader.ReadToEndAsync()
    $errAsync = $errReader.ReadToEndAsync()
    $bitti = $proc.WaitForExit([int]($TimeoutSec * 1000))
    if (-not $bitti) {
        Stop-MdrmOwnedProcess -Proc $proc -Job $is
        throw "KALDI. Zaman aşımı. Alt süreç kapatıldı. Stdin beklenmedi."
    }
    [void]$proc.WaitForExit()
    $stdout = ""
    $stderr = ""
    try { $stdout = [string]$outAsync.Result } catch { $stdout = "" }
    try { $stderr = [string]$errAsync.Result } catch { $stderr = "" }
    $cikis = [int]$proc.ExitCode
    if ($stderr -match "Bagimlilik yok: cryptography" -or $cikis -eq 3) {
        throw "Bagimlilik yok: cryptography. Kurulum .venv icinde yok. Global Python kullanilmadi."
    }
    $sonuc = New-Object psobject -Property @{ ExitCode = $cikis; Text = $stdout }
    [void]($sonuc | Add-Member -MemberType ScriptMethod -Name ToString -Value { return [string]$this.Text } -Force)
    return $sonuc
}

function Test-MdrmBpClmDinleme {
    $sonuc = @{ p443 = $false; p80 = $false }
    foreach ($cift in @(@(443, "p443"), @(80, "p80"))) {
        $istemci = New-Object System.Net.Sockets.TcpClient
        try {
            $gorev = $istemci.ConnectAsync("192.0.2.1", [int]$cift[0])
            if ($gorev.Wait(500) -and $istemci.Connected) { $sonuc[$cift[1]] = $true }
        } catch { }
        finally { $istemci.Dispose() }
    }
    return $sonuc
}

function Test-MdrmYukseltSirlari {
    param([Parameter(Mandatory = $true)][string]$Path)
    $gerekli = @("MDORM_DB_APP_PASSWORD", "MDORM_DB_OWNER_PASSWORD", "MDORM_PG_SUPER_PASSWORD", "MDORM_DATABASE_URL_OWNER", "PGPORT")
    $var = @{}
    Get-Content -LiteralPath $Path | ForEach-Object {
        if ($_ -match "^([^=]+)=(.*)$") { $var[$Matches[1]] = $Matches[2] }
    }
    foreach ($ad in $gerekli) {
        if (-not $var.ContainsKey($ad) -or [string]::IsNullOrWhiteSpace([string]$var[$ad])) { return $false }
    }
    return $true
}

function Join-MdrmYol {
    param([string]$Sol, [string]$Sag)
    $ayir = [IO.Path]::DirectorySeparatorChar
    if ($Sol -match '^[A-Za-z]:' -or $Sol.Contains('\')) { $ayir = '\' }
    return $Sol.TrimEnd('\', '/') + $ayir + $Sag.TrimStart('\', '/')
}

function ConvertTo-MdrmAdres {
    param([string]$Adres)
    $metin = ([string]$Adres).Trim().ToLowerInvariant()
    if ($metin.StartsWith('[') -and $metin.EndsWith(']') -and $metin.Length -ge 2) {
        $metin = $metin.Substring(1, $metin.Length - 2)
    }
    $herkes = '0.0.' + '0.0'
    if ($metin -eq '::' -or $metin -eq '::0' -or $metin -eq $herkes -or $metin -eq '*') { return '*' }
    if ($metin.StartsWith('::ffff:')) { $metin = $metin.Substring(7) }
    return $metin
}

function Test-MdrmDinlemeAyni {
    param([string]$Gelen, [string]$Beklenen)
    $sol = ConvertTo-MdrmAdres $Gelen
    $sag = ConvertTo-MdrmAdres $Beklenen
    if (-not $sol -or -not $sag) { return $false }
    if ($sol -eq $sag) { return $true }
    # Dinleyen tüm arabirimlerdeyse manifestteki özel adresi de karşılar.
    # Manifest joker ise yalnız 127.0.0.1 dinleyen eşleşmez.
    if ($sol -eq '*' -and $sag -ne '*') { return $true }
    return $false
}

function Get-MdrmSinirliGoruntu {
    param([Parameter(Mandatory = $true)][int]$ProcessId)
    if ($env:OS -ne "Windows_NT") { return "" }
    if (-not ("MdrmSurecYol" -as [type])) {
        Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class MdrmSurecYol {
  [DllImport("kernel32.dll", SetLastError = true)]
  public static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
  [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode, EntryPoint = "QueryFullProcessImageNameW")]
  public static extern bool QueryFullProcessImageNameW(IntPtr hProcess, int flags, StringBuilder name, ref int size);
  [DllImport("kernel32.dll", SetLastError = true)]
  public static extern bool CloseHandle(IntPtr handle);
  public static string Yol(int pid) {
    IntPtr h = OpenProcess(0x1000, false, pid);
    if (h == IntPtr.Zero) return "";
    try {
      int cap = 1024;
      StringBuilder sb = new StringBuilder(cap);
      if (!QueryFullProcessImageNameW(h, 0, sb, ref cap)) return "";
      return sb.ToString();
    } finally {
      CloseHandle(h);
    }
  }
}
"@
    }
    $yol = ""
    try { $yol = [string][MdrmSurecYol]::Yol($ProcessId) } catch { $yol = "" }
    return $yol
}

function ConvertTo-MdrmUtc {
    param($Deger, [int]$YerelSapmaDakika = -99999)
    if ($null -eq $Deger) { return $null }
    if ($Deger -is [datetime]) {
        $an = [datetime]$Deger
    } else {
        $metin = ([string]$Deger).Trim()
        if (-not $metin) { return $null }
        if ($metin -match '^(\d{14})\.(\d+)([+-])(\d+)$') {
            $an = [datetime]::ParseExact($Matches[1], "yyyyMMddHHmmss", [Globalization.CultureInfo]::InvariantCulture)
            $dakika = [int]$Matches[4]
            if ($Matches[3] -eq '+') { $dakika = -1 * $dakika }
            return [DateTime]::SpecifyKind($an.AddMinutes($dakika), [DateTimeKind]::Utc)
        }
        try {
            $an = [datetime]::Parse($metin, [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::RoundtripKind)
        } catch { return $null }
    }
    if ($an.Kind -eq [DateTimeKind]::Utc) { return $an }
    if ($an.Kind -eq [DateTimeKind]::Local) { return $an.ToUniversalTime() }
    $sapma = $YerelSapmaDakika
    if ($sapma -eq -99999) { $sapma = [int][TimeZoneInfo]::Local.GetUtcOffset($an).TotalMinutes }
    return [DateTime]::SpecifyKind($an.AddMinutes(-1 * $sapma), [DateTimeKind]::Utc)
}

function ConvertTo-MdrmTamYol {
    param([string]$Yol)
    $ham = ([string]$Yol).Trim()
    if ($ham.StartsWith('"') -and $ham.EndsWith('"') -and $ham.Length -ge 2) { $ham = $ham.Substring(1, $ham.Length - 2) }
    if (-not $ham) { return "" }
    $win = $false
    if ($ham -match '^[A-Za-z]:' -or $ham.StartsWith('\\')) { $win = $true }
    $ayir = $(if ($win) { '\' } else { [IO.Path]::DirectorySeparatorChar })
    $metin = $ham.Replace('/', $ayir).Replace('\', $ayir)
    if ($win) {
        $surucu = ""
        $govde = $metin
        if ($metin.Length -ge 2 -and $metin.Substring(1, 1) -eq ':') {
            $surucu = $metin.Substring(0, 2)
            $govde = $metin.Substring(2)
        }
        $parcalar = @($govde.Split([char]$ayir) | Where-Object { $_ -and $_ -ne '.' })
        $yigin = New-Object System.Collections.ArrayList
        foreach ($parca in $parcalar) {
            if ($parca -eq '..') {
                if ($yigin.Count -gt 0) { $yigin.RemoveAt($yigin.Count - 1) }
                continue
            }
            [void]$yigin.Add($parca)
        }
        $metin = $surucu
        if ($yigin.Count -gt 0) { $metin = $surucu + $ayir + ($yigin -join $ayir) }
        if ($env:OS -eq "Windows_NT") {
            $var = $false
            try { $var = Test-Path -LiteralPath $metin } catch { $var = $false }
            if ($var) {
                try { $metin = (Get-Item -LiteralPath $metin).FullName } catch { }
                if (-not ("MdrmUzunYol" -as [type])) {
                    Add-Type -TypeDefinition @"
using System.Runtime.InteropServices;
using System.Text;
public static class MdrmUzunYol {
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
  public static extern uint GetLongPathName(string shortPath, StringBuilder longPath, uint buffer);
}
"@
                }
                $tampon = New-Object System.Text.StringBuilder 1024
                $adet = [MdrmUzunYol]::GetLongPathName($metin, $tampon, 1024)
                if ($adet -gt 0 -and $adet -lt 1024) { $metin = $tampon.ToString() }
            }
        }
    } else {
        $var = $false
        try { $var = Test-Path -LiteralPath $metin } catch { $var = $false }
        if ($var) {
            try { $metin = (Get-Item -LiteralPath $metin).FullName } catch { }
        } else {
            try { $metin = [IO.Path]::GetFullPath($metin) } catch { }
        }
    }
    return $metin.TrimEnd($ayir).ToLowerInvariant()
}

function Test-MdrmAyniYol {
    param([string]$Sol, [string]$Sag)
    $bir = ConvertTo-MdrmTamYol $Sol
    $iki = ConvertTo-MdrmTamYol $Sag
    if (-not $bir -or -not $iki) { return $false }
    return ($bir -eq $iki)
}

function Get-MdrmVenvPython {
    param([Parameter(Mandatory = $true)][string]$Kok)
    return (Join-MdrmYol (Join-MdrmYol (Join-MdrmYol $Kok ".venv") "Scripts") "python.exe")
}

function Get-MdrmPyvenvHome {
    param([Parameter(Mandatory = $true)][string]$Kok)
    $dosya = Join-MdrmYol (Join-MdrmYol $Kok ".venv") "pyvenv.cfg"
    $var = $false
    try { $var = Test-Path -LiteralPath $dosya } catch { $var = $false }
    if (-not $var) { return "" }
    $satirlar = [IO.File]::ReadAllLines($dosya)
    foreach ($satir in $satirlar) {
        if ($satir -match '^\s*home\s*=\s*(.*)$') { return ([string]$Matches[1]).Trim().Trim('"') }
    }
    return ""
}

function Test-MdrmSaglikSurum {
    param([string]$Beklenen, [string]$Gelen, [string]$Durum)
    if ($Gelen) { return ($Gelen -eq $Beklenen) }
    if ($Durum -eq "hazir" -and $Beklenen.StartsWith("0.1.100")) { return $true }
    return $false
}

function Test-MdrmWindowsKimlikKarar {
    param(
        [Parameter(Mandatory = $true)]$Baglantilar,
        [Parameter(Mandatory = $true)]$Surecler,
        [Parameter(Mandatory = $true)][string]$Kok,
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][string]$Dinleme,
        [int]$BaslaticiPid = 0,
        [string]$Surum = "",
        [string]$SaglikSurum = "",
        [string]$SaglikDurum = "",
        [string]$PyvenvHome = "",
        $PidDosyaZamani = $null,
        [int]$YerelSapmaDakika = -99999
    )
    $neden = @()
    $harita = @{}
    foreach ($s in @($Surecler)) {
        if ($null -eq $s) { continue }
        $harita[[int]$s.ProcessId] = $s
    }
    $venvPython = Get-MdrmVenvPython -Kok $Kok
    $tabanPython = ""
    if ($PyvenvHome) { $tabanPython = Join-MdrmYol $PyvenvHome "python.exe" }
    $aday = $null
    $yolOkunamadi = $false
    $zamanUymaz = $false
    foreach ($b in @($Baglantilar)) {
        if ($null -eq $b) { continue }
        $yerelPort = 0
        try { $yerelPort = [int]$b.LocalPort } catch { $yerelPort = 0 }
        if ($yerelPort -ne $Port) { continue }
        if ([string]$b.State -ne "Listen") { continue }
        if (-not (Test-MdrmDinlemeAyni ([string]$b.LocalAddress) $Dinleme)) { continue }
        $dinleyen = 0
        try { $dinleyen = [int]$b.OwningProcess } catch { $dinleyen = 0 }
        if ($dinleyen -lt 1 -or -not $harita.ContainsKey($dinleyen)) { continue }
        $kayit = $harita[$dinleyen]
        $ebeveyn = 0
        try { $ebeveyn = [int]$kayit.ParentProcessId } catch { $ebeveyn = 0 }
        $dogrudan = ($BaslaticiPid -gt 0 -and $dinleyen -eq $BaslaticiPid)
        $cocuk = ($BaslaticiPid -gt 0 -and $ebeveyn -eq $BaslaticiPid)
        if (-not $dogrudan -and -not $cocuk) { continue }
        if (-not $harita.ContainsKey($BaslaticiPid)) { continue }
        $basExe = [string]$harita[$BaslaticiPid].ExecutablePath
        $dinExe = [string]$kayit.ExecutablePath
        if (-not $basExe.Trim() -or -not $dinExe.Trim()) { $yolOkunamadi = $true; continue }
        if (-not (Test-MdrmAyniYol $basExe $venvPython)) { continue }
        if ($dogrudan) {
            if (-not (Test-MdrmAyniYol $dinExe $venvPython)) { continue }
        } elseif (-not $tabanPython -or -not (Test-MdrmAyniYol $dinExe $tabanPython)) {
            continue
        }
        $basZaman = ConvertTo-MdrmUtc $harita[$BaslaticiPid].CreationDate -YerelSapmaDakika $YerelSapmaDakika
        $dinZaman = ConvertTo-MdrmUtc $kayit.CreationDate -YerelSapmaDakika $YerelSapmaDakika
        if ($null -eq $basZaman -or $null -eq $dinZaman -or $dinZaman -lt $basZaman) { $zamanUymaz = $true; continue }
        if ($null -ne $PidDosyaZamani) {
            $dosyaZaman = ConvertTo-MdrmUtc $PidDosyaZamani -YerelSapmaDakika $YerelSapmaDakika
            if ($null -eq $dosyaZaman -or $dosyaZaman -lt $basZaman.AddSeconds(-2)) { $zamanUymaz = $true; continue }
        }
        $aday = $kayit
        break
    }
    if ($null -eq $aday) {
        if ($yolOkunamadi) { $neden += "YOL_OKUNAMADI" }
        elseif ($zamanUymaz) { $neden += "ZAMAN" }
        else {
            if ($BaslaticiPid -gt 0 -and -not $harita.ContainsKey($BaslaticiPid)) { $neden += "PID" }
            if ($null -eq $Baglantilar -or @($Baglantilar).Count -lt 1) { $neden += "PORT" } else { $neden += "YOL" }
        }
    }
    if (-not (Test-MdrmSaglikSurum -Beklenen $Surum -Gelen $SaglikSurum -Durum $SaglikDurum)) { $neden += "SURUM" }
    return @{ uygun = ($neden.Count -eq 0); neden = $neden }
}

function Test-MdrmWindowsKimlik {
    param(
        [Parameter(Mandatory = $true)][string]$Kok,
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][string]$Dinleme,
        [int]$BaslaticiPid = 0,
        [string]$Surum = "",
        [string]$SaglikSurum = "",
        [string]$SaglikDurum = "",
        [string]$PidDosya = ""
    )
    $bag = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    $ham = @()
    $gorulen = @{}
    foreach ($b in $bag) {
        $gez = 0
        try { $gez = [int]$b.OwningProcess } catch { $gez = 0 }
        $derinlik = 0
        while ($gez -gt 0 -and $derinlik -lt 8 -and -not $gorulen.ContainsKey([string]$gez)) {
            $kayit = Get-CimInstance -ClassName Win32_Process -Filter ("ProcessId=" + $gez) -ErrorAction SilentlyContinue
            if ($null -eq $kayit) { break }
            $ham += $kayit
            $gorulen[[string]$gez] = $true
            $sonraki = 0
            try { $sonraki = [int]$kayit.ParentProcessId } catch { $sonraki = 0 }
            $gez = $sonraki
            $derinlik++
        }
    }
    if ($BaslaticiPid -gt 0 -and -not $gorulen.ContainsKey([string]$BaslaticiPid)) {
        $kayit = Get-CimInstance -ClassName Win32_Process -Filter ("ProcessId=" + $BaslaticiPid) -ErrorAction SilentlyContinue
        if ($null -ne $kayit) { $ham += $kayit }
    }
    $surec = @()
    foreach ($kayit in $ham) {
        $yol = [string]$kayit.ExecutablePath
        if (-not $yol.Trim()) { $yol = Get-MdrmSinirliGoruntu -ProcessId ([int]$kayit.ProcessId) }
        $surec += [pscustomobject]@{
            ProcessId = [int]$kayit.ProcessId
            ParentProcessId = [int]$kayit.ParentProcessId
            ExecutablePath = $yol
            CommandLine = [string]$kayit.CommandLine
            CreationDate = $kayit.CreationDate
            Name = [string]$kayit.Name
        }
    }
    $dosyaZaman = $null
    if ($PidDosya) {
        $var = $false
        try { $var = Test-Path -LiteralPath $PidDosya } catch { $var = $false }
        if (-not $var) { $dosyaZaman = [datetime]::MinValue }
        else {
            $okunan = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import os,sys,datetime; print(datetime.datetime.fromtimestamp(os.stat(sys.argv[1]).st_mtime, datetime.timezone.utc).isoformat())", $PidDosya) -TimeoutSec 20
            if ($okunan.ExitCode -ne 0 -or -not $okunan.Text) { $dosyaZaman = [datetime]::MinValue }
            else { $dosyaZaman = [datetime]::Parse($okunan.Text.Trim()) }
        }
    }
    return Test-MdrmWindowsKimlikKarar -Baglantilar $bag -Surecler $surec -Kok $Kok -Port $Port -Dinleme $Dinleme -BaslaticiPid $BaslaticiPid -Surum $Surum -SaglikSurum $SaglikSurum -SaglikDurum $SaglikDurum -PyvenvHome (Get-MdrmPyvenvHome -Kok $Kok) -PidDosyaZamani $dosyaZaman
}

function Invoke-MdrmYukseltSaglik {
    param(
        [Parameter(Mandatory = $true)][string]$Scheme,
        [string]$SertifikaYol = "",
        [Parameter(Mandatory = $true)][string]$Adres,
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][string]$BeklenenSurum,
        [int]$ZamanAsimiSaniye = 30,
        [string]$PidDosya = "",
        [string]$YerelBilet = "",
        [switch]$HazirYeter
    )
    $script:MdrmSonSaglikGovde = $null
    $oncekiGuven = [System.Net.ServicePointManager]::ServerCertificateValidationCallback
    try {
        if ($Scheme -eq "https") {
            if (-not $SertifikaYol -or -not (Test-Path -LiteralPath $SertifikaYol)) { throw "HTTPS sağlık için sertifika yolu yok." }
            $pem = [IO.File]::ReadAllText($SertifikaYol)
            $govde = ($pem -replace "-----BEGIN CERTIFICATE-----", "" -replace "-----END CERTIFICATE-----", "" -replace "\s", "")
            $ham = [Convert]::FromBase64String($govde)
            $yerelSha = [System.Security.Cryptography.SHA256]::Create().ComputeHash($ham)
            $script:MdrmBeklenenSha256 = ([BitConverter]::ToString($yerelSha) -replace "-", "")
            [System.Net.ServicePointManager]::ServerCertificateValidationCallback = {
                param($sender, $certificate, $chain, $sslPolicyErrors)
                if ($null -eq $certificate -or -not $script:MdrmBeklenenSha256) { return $false }
                $gelen = [System.Security.Cryptography.SHA256]::Create().ComputeHash($certificate.GetRawCertData())
                $gelenMetin = ([BitConverter]::ToString($gelen) -replace "-", "")
                return ($gelenMetin -eq $script:MdrmBeklenenSha256)
            }
        } elseif ($Scheme -ne "http") {
            throw "Sağlık şeması http veya https olmalıdır."
        }
        $handler = New-Object System.Net.Http.HttpClientHandler
        $handler.UseProxy = $false
        if ($Scheme -eq "https") {
            if (-not ("MdrmTlsPin" -as [type])) {
                Add-Type -TypeDefinition @"
using System;
using System.Net.Http;
using System.Net.Security;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
public static class MdrmTlsPin {
  public static string Expected;
  public static bool Check(HttpRequestMessage req, X509Certificate2 cert, X509Chain chain, SslPolicyErrors errors) {
    if (cert == null || string.IsNullOrEmpty(Expected)) return false;
    using (var sha = SHA256.Create()) {
      var text = BitConverter.ToString(sha.ComputeHash(cert.RawData)).Replace("-", "");
      return string.Equals(text, Expected, StringComparison.OrdinalIgnoreCase);
    }
  }
}
"@
            }
            [MdrmTlsPin]::Expected = $script:MdrmBeklenenSha256
            $tip = [Func[System.Net.Http.HttpRequestMessage, System.Security.Cryptography.X509Certificates.X509Certificate2, System.Security.Cryptography.X509Certificates.X509Chain, System.Net.Security.SslPolicyErrors, bool]]
            $handler.ServerCertificateCustomValidationCallback = [Delegate]::CreateDelegate($tip, [MdrmTlsPin].GetMethod("Check"))
        }
        $istemci = [System.Net.Http.HttpClient]::new($handler)
        $istemci.Timeout = [TimeSpan]::FromSeconds(3)
        $saglikSon = (Get-Date).AddSeconds($ZamanAsimiSaniye)
        $health = $null
        try {
            while ((Get-Date) -lt $saglikSon) {
                if ($PidDosya -and (Test-Path -LiteralPath $PidDosya)) {
                    $apiPid = 0
                    try { $apiPid = [int](Get-Content -LiteralPath $PidDosya | Select-Object -First 1) } catch { $apiPid = 0 }
                    if ($apiPid -gt 0 -and -not (Get-Process -Id $apiPid -ErrorAction SilentlyContinue)) {
                        throw "API süreci yok. Sağlık beklenmedi."
                    }
                }
                try {
                    $uri = $Scheme + "://" + $Adres + ":" + $Port + "/v1/health"
                    $istek = [System.Net.Http.HttpRequestMessage]::new([System.Net.Http.HttpMethod]::Get, $uri)
                    if ($YerelBilet) { [void]$istek.Headers.TryAddWithoutValidation("X-MDORM-Yerel", $YerelBilet) }
                    $yanit = $istemci.SendAsync($istek).GetAwaiter().GetResult()
                    if ([int]$yanit.StatusCode -eq 200) {
                        $metin = $yanit.Content.ReadAsStringAsync().GetAwaiter().GetResult()
                        $yeniGovde = $metin | ConvertFrom-Json
                        $script:MdrmSonSaglikGovde = $yeniGovde
                        if ([string]$yeniGovde.surum -eq $BeklenenSurum) { $health = $yanit; break }
                        if ($HazirYeter -and [string]$yeniGovde.durum -eq "hazir") { $health = $yanit; break }
                    }
                } catch {
                    $health = $null
                }
                Start-Sleep -Seconds 1
            }
        } finally {
            $istemci.Dispose()
            $handler.Dispose()
        }
        if ($null -eq $health) { throw ("Sağlık kontrolü zaman aşımına düştü. Beklenen sürüm: " + $BeklenenSurum) }
    } finally {
        [System.Net.ServicePointManager]::ServerCertificateValidationCallback = $oncekiGuven
    }
}

function Invoke-MdrmGeriYetki {
    param(
        [Parameter(Mandatory = $true)][string]$GrantSql,
        [Parameter(Mandatory = $true)][string]$WorkFile,
        [Parameter(Mandatory = $true)][string]$Psql,
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][string]$Database,
        [Parameter(Mandatory = $true)][string]$AclDosya
    )
    if (-not (Test-Path -LiteralPath $GrantSql)) { throw "Yetki dosyasi yok. Uygulanmadi." }
    if (-not $env:MDORM_DATABASE_URL_OWNER) { throw "Sahip baglantisi yok. Yetki uygulanmadi." }
    if (-not $env:MDORM_DB_OWNER_PASSWORD -or -not $env:MDORM_DB_APP_PASSWORD) { throw "Yetki sifresi yok. Uygulanmadi." }
    $kaynak = (Get-FileHash -Algorithm SHA256 -LiteralPath $GrantSql).Hash.ToLowerInvariant()
    $ust = Split-Path -Parent $WorkFile
    if (-not (Test-Path -LiteralPath $ust)) { New-Item -ItemType Directory -Force -Path $ust | Out-Null }
    $girdi = @{ source = [string]$GrantSql; dest = [string]$WorkFile; owner_url = [string]$env:MDORM_DATABASE_URL_OWNER; database = [string]$Database } | ConvertTo-Json -Compress
    $dar = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.grants import narrow_grant_yaz; from mdorm.machine_io import read_json_stdin; raw=read_json_stdin(); print(narrow_grant_yaz(raw['source'], raw['dest'], raw['owner_url'], raw['database']))") -StdinText $girdi -TimeoutSec 60 -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($dar.ExitCode -ne 0) { throw "Yetki daraltilamadi. Paket dosyasina yazilmadi." }
    $sonra = (Get-FileHash -Algorithm SHA256 -LiteralPath $GrantSql).Hash.ToLowerInvariant()
    if ($sonra -ne $kaynak) { throw "Kaynak ozeti uyusmuyor. Paket yetki dosyasi degisti." }
    $mod = "yerinde"
    if ($Database -ne "mdorm_dev") { $mod = "geri" }
    $uygula = Invoke-MdrmNative -FilePath $Psql -ArgumentList @("-h","127.0.0.1","-p",[string]$Port,"-U","mdorm_owner","-d",$Database,"-v","ON_ERROR_STOP=1","-v",("mdorm_grant_database=" + $Database),"-v",("mdorm_grant_mode=" + $mod),"-f",$WorkFile) -ChildEnvironment @{ PGPASSWORD = [string]$env:MDORM_DB_OWNER_PASSWORD }
    if ($uygula.ExitCode -ne 0) { throw "Yetki psql ile uygulanamadi." }
    if (-not $env:MDORM_PG_SUPER_PASSWORD -or -not $env:PGPORT) { throw "ACL geri yukleme icin bootstrap sirri yok." }
    $girdi2 = @{ database = [string]$Database; dosya = [string]$AclDosya } | ConvertTo-Json -Compress
    $oku = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,os,sys; from urllib.parse import quote; from mdorm.acl import acl_geri; from mdorm.machine_io import read_json_stdin; raw=read_json_stdin(); url='postgresql+psycopg://mdorm_bootstrap:'+quote(os.environ['MDORM_PG_SUPER_PASSWORD'], safe='')+'@127.0.0.1:'+os.environ['PGPORT']+'/'+raw['database']; rapor=acl_geri(url, raw['database'], json.load(open(raw['dosya'], encoding='utf-8'))); print(json.dumps({'fark': rapor['fark'], 'ornek': rapor['ornek']}, ensure_ascii=False)); sys.exit(0 if rapor['fark']==0 else 1)") -StdinText $girdi2 -TimeoutSec 60 -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot); MDORM_PG_SUPER_PASSWORD = [string]$env:MDORM_PG_SUPER_PASSWORD; PGPORT = [string]$env:PGPORT }
    if ($oku.ExitCode -ne 0) { throw ("Geri alinan ACL anlik goruntuyle ayni degil. " + [string]$oku.Text) }
}

function Assert-MdrmOverlayKaynak {
    param(
        [Parameter(Mandatory = $true)][string]$Source,
        [Parameter(Mandatory = $true)][string]$ExpectedHash,
        [Parameter(Mandatory = $true)][string]$Relative
    )
    $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $Source).Hash.ToLowerInvariant()
    if ($actual -ne $ExpectedHash.Trim().ToLowerInvariant()) { throw "Kaynak özeti uyuşmuyor: $Relative. Kopyalanmadı." }
}

function Test-MdrmAltYol {
    param(
        [Parameter(Mandatory = $true)][string]$Child,
        [Parameter(Mandatory = $true)][string]$Parent
    )
    $ayir = [IO.Path]::DirectorySeparatorChar
    $childFull = [IO.Path]::GetFullPath($Child).TrimEnd('\', '/').Replace('\', $ayir).Replace('/', $ayir)
    $parentFull = [IO.Path]::GetFullPath($Parent).TrimEnd('\', '/').Replace('\', $ayir).Replace('/', $ayir)
    if ($childFull.Equals($parentFull, [StringComparison]::OrdinalIgnoreCase)) { return $false }
    return $childFull.StartsWith($parentFull + $ayir, [StringComparison]::OrdinalIgnoreCase)
}

function Get-MdrmKurulumPortu {
    param([Parameter(Mandatory = $true)][string]$InstallRoot)
    $manifest = Join-Path $InstallRoot "install-manifest.json"
    if (-not (Test-Path -LiteralPath $manifest)) { return $null }
    try {
        $govde = (Read-MdrmUtf8Text -Path $manifest) | ConvertFrom-Json
    } catch {
        return $null
    }
    if ($null -eq $govde -or $null -eq $govde.port -or [string]$govde.port -eq "") { return $null }
    $sayi = 0
    if (-not [int]::TryParse([string]$govde.port, [ref]$sayi)) { return $null }
    if ($sayi -lt 1 -or $sayi -gt 65535) { return $null }
    return $sayi
}

function Clear-MdrmProvaOrtami {
    foreach ($item in @(Get-ChildItem Env: | Where-Object { $_.Name -like "MDORM_PROVA_*" })) {
        Push-MdrmCallerEnv -Name $item.Name -Value ([string]$item.Value)
        Remove-Item -Path ("Env:" + $item.Name) -ErrorAction SilentlyContinue
    }
}

function Convert-MdrmRel {
    param([AllowEmptyString()][string]$Text = "")
    return ([string]$Text).Replace("\", "/").Trim().TrimStart("./")
}

function Test-MdrmProvaKaplamaKir {
    param(
        [Parameter(Mandatory = $true)][string]$Relative,
        [string]$InstallRoot = ""
    )
    if (-not $env:MDORM_PROVA_KAPLAMADA_KIR) { return $false }
    $beklenen = Convert-MdrmRel -Text ([string]$env:MDORM_PROVA_KAPLAMADA_KIR)
    $gelen = Convert-MdrmRel -Text $Relative
    if (-not $beklenen -or $beklenen -ne $gelen) { return $false }
    if ([string]$env:MDORM_ENV -ne "dev" -and [string]$env:MDORM_ENV -ne "DEV") { return $false }
    if (-not $InstallRoot) { return $false }
    $port = Get-MdrmKurulumPortu -InstallRoot $InstallRoot
    if ($null -eq $port) { return $false }
    if ($port -eq 8741) { return $false }
    return $true
}

function Resolve-MdrmGeriKarar {
    param(
        [AllowEmptyString()][string]$Metin = ""
    )
    $satirlar = @($Metin -split "`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $son = ""
    if ($satirlar.Count -gt 0) { $son = [string]$satirlar[$satirlar.Count - 1] }
    if ($son -eq "Geri alma ESIT" -or $son -eq "Veritabani ESIT") { return "ESIT" }
    if ($Metin -match "KALDI") { return "KALDI" }
    return "HATA"
}

function Read-MdrmKaplamaListe {
    param([Parameter(Mandatory = $true)][string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) { return @() }
    return @(Get-Content -LiteralPath $Path | Where-Object { $_ -and $_.Trim() })
}

function Add-MdrmKaplamaListe {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Relative
    )
    $satir = @(Read-MdrmKaplamaListe -Path $Path)
    if ($satir -notcontains $Relative) { $satir += $Relative }
    Write-MdrmAtomicText -Path $Path -Text (($satir -join "`n") + "`n")
}

function Restore-MdrmKaplamaDosyalari {
    param(
        [Parameter(Mandatory = $true)][string]$InstallRoot,
        [Parameter(Mandatory = $true)][string]$BackupRoot
    )
    $install = [IO.Path]::GetFullPath($InstallRoot)
    $backup = [IO.Path]::GetFullPath($BackupRoot)
    $prefix = $install.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    foreach ($rel in @(Read-MdrmKaplamaListe -Path (Join-Path $backup "degisen.txt"))) {
        $src = Join-Path $backup ($rel -replace "/", "\")
        $dst = Join-Path $install ($rel -replace "/", "\")
        if (-not ([IO.Path]::GetFullPath($dst).StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase))) { throw "Hedef kaçışı: $rel" }
        if (-not (Test-Path -LiteralPath $src)) { throw "KALDI. Yedek dosyası yok: $rel" }
        $parent = Split-Path -Parent $dst
        if ($parent -and -not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        Copy-Item -LiteralPath $src -Destination $dst -Force
    }
    foreach ($rel in @(Read-MdrmKaplamaListe -Path (Join-Path $backup "eklenen.txt"))) {
        $dst = Join-Path $install ($rel -replace "/", "\")
        $full = [IO.Path]::GetFullPath($dst)
        if (-not $full.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) { throw "Silme kaçışı: $rel" }
        if (Test-Path -LiteralPath $full) { Remove-Item -LiteralPath $full -Force }
    }
    foreach ($rel in @(Read-MdrmKaplamaListe -Path (Join-Path $backup "degisen.txt"))) {
        $src = Join-Path $backup ($rel -replace "/", "\")
        $dst = Join-Path $install ($rel -replace "/", "\")
        $a = (Get-FileHash -Algorithm SHA256 -LiteralPath $src).Hash.ToLowerInvariant()
        $b = (Get-FileHash -Algorithm SHA256 -LiteralPath $dst).Hash.ToLowerInvariant()
        if ($a -ne $b) { throw "KALDI. Kaplama dosya ozeti esit degil: $rel" }
    }
    foreach ($rel in @(Read-MdrmKaplamaListe -Path (Join-Path $backup "eklenen.txt"))) {
        $dst = Join-Path $install ($rel -replace "/", "\")
        if (Test-Path -LiteralPath $dst) { throw "KALDI. Eklenen dosya duruyor: $rel" }
        $parent = Split-Path -Parent ([IO.Path]::GetFullPath($dst))
        while ($parent -and (Test-MdrmAltYol -Child $parent -Parent $install)) {
            if (-not (Test-Path -LiteralPath $parent)) {
                $parent = Split-Path -Parent $parent
                continue
            }
            $kalan = @(Get-ChildItem -LiteralPath $parent -Force -ErrorAction SilentlyContinue)
            if ($kalan.Count -gt 0) { break }
            Remove-Item -LiteralPath $parent -Force -ErrorAction SilentlyContinue
            if (Test-Path -LiteralPath $parent) { break }
            $parent = Split-Path -Parent $parent
        }
    }
    Write-Output "Kaplama dosyalari ESIT."
}

function Copy-MdrmManifestAyrica {
    param(
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$Source,
        [Parameter(Mandatory = $true)][string]$Destination
    )
    if (-not $Source -or -not (Test-Path -LiteralPath $Source)) { return $false }
    $src = [IO.Path]::GetFullPath($Source)
    $dst = [IO.Path]::GetFullPath($Destination)
    if ($src.Equals($dst, [StringComparison]::OrdinalIgnoreCase)) { return $false }
    Copy-Item -LiteralPath $src -Destination $dst -Force
    return $true
}

function Resolve-MdrmYerindeYedek {
    param(
        [Parameter(Mandatory = $true)][string]$BackupDir,
        [AllowEmptyString()][string]$BackupFile = "",
        [AllowEmptyString()][string]$YedekSha256 = ""
    )
    if ($BackupFile) {
        return @{ yol = [string]$BackupFile; sha256 = [string]$YedekSha256 }
    }
    $kayit = Join-Path $BackupDir "yerinde-onceki-yedek.json"
    if (-not (Test-Path -LiteralPath $kayit)) { throw "KALDI. Goc oncesi yedek kaydi yok. -BackupFile verilmedi. Yazilmadi." }
    $obj = (Read-MdrmUtf8Text -Path $kayit) | ConvertFrom-Json
    $yol = [string]$obj.yol
    if (-not $yol -or -not (Test-Path -LiteralPath $yol)) { throw "KALDI. Kayitli yedek dosyasi yok. Yazilmadi." }
    $sha = [string]$obj.sha256
    if ($YedekSha256) { $sha = [string]$YedekSha256 }
    return @{ yol = $yol; sha256 = $sha }
}

function Test-MdrmInstalledClusterRunning {
    param([Parameter(Mandatory = $true)][string]$DataDirectory)
    # postmaster.pid satır 1 pid, satır 2 veri dizini. Çalışan kurulum kümesinde pg_ctl start yok.
    $expected = [IO.Path]::GetFullPath($DataDirectory).TrimEnd('\', '/')
    $pidFile = Join-Path $expected "postmaster.pid"
    if (-not (Test-Path -LiteralPath $pidFile)) { return $false }
    $lines = @(Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue)
    if ($lines.Count -lt 2) { return $false }
    $procId = 0
    if (-not [int]::TryParse(([string]$lines[0]).Trim(), [ref]$procId)) { return $false }
    if ($procId -le 0) { return $false }
    if (-not (Get-Process -Id $procId -ErrorAction SilentlyContinue)) { return $false }
    $recorded = ([string]$lines[1]).Trim().TrimEnd('\', '/')
    if (-not $recorded) { return $false }
    try { $recordedFull = [IO.Path]::GetFullPath($recorded).TrimEnd('\', '/') } catch { return $false }
    return $recordedFull.Equals($expected, [StringComparison]::OrdinalIgnoreCase)
}

function Sync-MdrmKaplamaKok {
    param([Parameter(Mandatory = $true)][string]$RuntimeRoot)
    # Bayat kaplama-kok.txt, geri almayı eski koda döndürmesin. Veritabanına yazılmaz.
    $runtime = [IO.Path]::GetFullPath($RuntimeRoot)
    $kayit = Join-Path $runtime "backup\kaplama-kok.txt"
    if (-not (Test-Path -LiteralPath $kayit)) { return }
    $manifestPath = Join-Path $runtime "install-manifest.json"
    if (-not (Test-Path -LiteralPath $manifestPath)) { throw "KALDI. Manifest yok. Kaplama koku dogrulanmadi. Veritabani degismedi." }
    $manifest = (Read-MdrmUtf8Text -Path $manifestPath) | ConvertFrom-Json
    $surum = [string]$manifest.surum
    if (-not $surum) { throw "KALDI. Manifest surumu yok. Veritabani degismedi." }
    $hedef = (Read-MdrmUtf8Text -Path $kayit).Trim()
    $uyusmaz = $true
    if ($hedef -and (Test-Path -LiteralPath $hedef)) {
        $eskiManifest = Join-Path $hedef "install-manifest.json"
        if (Test-Path -LiteralPath $eskiManifest) {
            $eski = (Read-MdrmUtf8Text -Path $eskiManifest) | ConvertFrom-Json
            if ([string]$eski.surum -eq $surum) { $uyusmaz = $false }
        } else {
            $leaf = Split-Path -Leaf $hedef
            if ($leaf.StartsWith($surum + "-")) { $uyusmaz = $false }
        }
    }
    if (-not $uyusmaz) { return }
    $stamp = Get-Date -Format "yyyyMMddHHmmss"
    $yeni = Join-Path $runtime ("backup\" + $surum + "-" + $stamp)
    if (Test-Path -LiteralPath $yeni) { throw "KALDI. Kaplama yedegi cakisti. Veritabani degismedi." }
    New-Item -ItemType Directory -Force -Path $yeni | Out-Null
    $liste = New-Object System.Collections.Generic.List[string]
    foreach ($rel in @("install-manifest.json", "mdorm\__init__.py")) {
        $src = Join-Path $runtime $rel
        if (-not (Test-Path -LiteralPath $src)) { continue }
        $dst = Join-Path $yeni $rel
        $parent = Split-Path -Parent $dst
        if ($parent -and -not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        Copy-Item -LiteralPath $src -Destination $dst -Force
        [void]$liste.Add(($rel -replace "\\", "/"))
    }
    if ($liste.Count -lt 1) { throw "KALDI. Guncel kaplama yedegi alinamadi. Veritabani degismedi." }
    Write-MdrmAtomicText -Path (Join-Path $yeni "degisen.txt") -Text (($liste.ToArray() -join "`n") + "`n")
    Write-MdrmAtomicText -Path (Join-Path $yeni "eklenen.txt") -Text "`n"
    Write-MdrmAtomicText -Path $kayit -Text ($yeni + "`n")
    Write-Output "Bayat kaplama koku guncel kurulumdan yenilendi."
}

function Resolve-MdrmKaplamaKok {
    param([Parameter(Mandatory = $true)][string]$RuntimeRoot)
    $kayit = Join-Path $RuntimeRoot "backup\kaplama-kok.txt"
    if (-not (Test-Path -LiteralPath $kayit)) { throw "KALDI. Kaplama yedek yolu yok. Dizin taranmadı." }
    $backupRootPath = (Read-MdrmUtf8Text -Path $kayit).Trim()
    if (-not $backupRootPath) { throw "KALDI. Kaplama yedek yolu yok. Dizin taranmadı." }
    $installFull = [IO.Path]::GetFullPath($RuntimeRoot).TrimEnd('\', '/')
    $backupFull = [IO.Path]::GetFullPath($backupRootPath)
    $ayir = [IO.Path]::DirectorySeparatorChar
    if (-not ($backupFull.StartsWith($installFull + $ayir, [StringComparison]::OrdinalIgnoreCase) -or $backupFull.StartsWith($installFull + '\', [StringComparison]::OrdinalIgnoreCase))) {
        throw "KALDI. Kaplama yedek yolu kurulumun dışında. Dizin taranmadı."
    }
    if (-not (Test-Path -LiteralPath $backupFull)) { throw "KALDI. Kaplama yedek klasörü yok. Dizin taranmadı." }
    return $backupFull
}

function New-MdrmSwapName {
    $rng = New-Object System.Security.Cryptography.RNGCryptoServiceProvider
    $bytes = New-Object byte[] 3
    $rng.GetBytes($bytes)
    $hex = -join ($bytes | ForEach-Object { $_.ToString("x2") })
    return ("mdorm_swap_" + $hex)
}

function Invoke-MdrmDropSwapDatabase {
    param(
        [Parameter(Mandatory = $true)][string]$Psql,
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][string]$Side,
        [Parameter(Mandatory = $true)][string]$SuperPassword,
        [string]$LogPath = "",
        [int]$TimeoutSec = 60
    )
    if ($Side -notmatch '^mdorm_swap_[0-9a-f]{6}$') { throw "KALDI. Takas adi uygun degil. Canli ad yazilmadi." }
    $term = "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$Side' AND pid <> pg_backend_pid()"
    $drop = "DROP DATABASE IF EXISTS $Side"
    if ($term -match 'mdorm_dev' -or $drop -match 'mdorm_dev') { throw "KALDI. Takas temizligi canli adi tasir." }
    $sifre = @{ PGPASSWORD = [string]$SuperPassword }
    $null = Invoke-MdrmNative -FilePath $Psql -ArgumentList @("-h","127.0.0.1","-p",[string]$Port,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-c",$term) -TimeoutSec $TimeoutSec -LogPath $LogPath -ChildEnvironment $sifre
    $sil = Invoke-MdrmNative -FilePath $Psql -ArgumentList @("-h","127.0.0.1","-p",[string]$Port,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-c",$drop) -TimeoutSec $TimeoutSec -LogPath $LogPath -ChildEnvironment $sifre
    if ($sil.ExitCode -ne 0) { throw "KALDI. Takas veritabani dusmedi. Canli ad yazilmadi." }
}

function Invoke-MdrmYerindeRestore {
    param(
        [Parameter(Mandatory = $true)][string]$Psql,
        [Parameter(Mandatory = $true)][string]$PgRestore,
        [Parameter(Mandatory = $true)][string]$PlainDump,
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][string]$SuperPassword,
        [Parameter(Mandatory = $true)][string]$OwnerPassword,
        [Parameter(Mandatory = $true)][string]$LogPath,
        [Parameter(Mandatory = $true)][string]$SqlPath,
        [Parameter(Mandatory = $true)][string]$GrantSql,
        [Parameter(Mandatory = $true)][string]$AppUrl,
        [Parameter(Mandatory = $true)]        [string]$OwnerUrl,
        [string]$AclDosya = "",
        [int]$TimeoutSec = 600
    )
    # pg_restore boru miras almaz. Invoke-MdrmNative stdin'i kapatir, sureyi keser, stderr'i dosyaya yazar.
    # Hedef bos takas veritabanidir. mdorm_dev bu adimda silinmez. Yabanci surec secilmez.
    if ($Port -lt 1 -or $Port -gt 65535) { throw "KALDI. Proje PostgreSQL portu yok. Geri alma baglanmadi." }
    if (-not $SuperPassword -or -not $OwnerPassword) { throw "KALDI. Rol siri yok. Geri alma baglanmadi." }
    if (-not (Test-Path -LiteralPath $PlainDump)) { throw "KALDI. Cozulmus yedek yok. Canli ad degismedi." }
    $side = New-MdrmSwapName
    $created = $false
    $utf8 = New-Object System.Text.UTF8Encoding $false
    $logDir = Split-Path -Parent $LogPath
    if ($logDir -and -not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
    [void][IO.File]::WriteAllText($LogPath, "", $utf8)
    $superEnv = @{ PGPASSWORD = [string]$SuperPassword }
    $ownerEnv = @{ PGPASSWORD = [string]$OwnerPassword }
    try {
        $probe = Invoke-MdrmNative -FilePath $Psql -ArgumentList @("-h","127.0.0.1","-p",[string]$Port,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-At","-c","SELECT inet_server_port()") -TimeoutSec $TimeoutSec -LogPath $LogPath -ChildEnvironment $superEnv
        if ($probe.ExitCode -ne 0 -or $probe.Text.Trim() -ne [string]$Port) { throw "KALDI. Baglanan port istenen port degil. Geri alma yazilmadi." }
        Invoke-MdrmDropSwapDatabase -Psql $Psql -Port $Port -Side $side -SuperPassword $SuperPassword -LogPath $LogPath -TimeoutSec $TimeoutSec
        $create = "CREATE DATABASE $side OWNER mdorm_owner TEMPLATE template0 ENCODING 'UTF8' LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR'"
        $ac = Invoke-MdrmNative -FilePath $Psql -ArgumentList @("-h","127.0.0.1","-p",[string]$Port,"-U","mdorm_bootstrap","-d","postgres","-v","ON_ERROR_STOP=1","-c",$create) -TimeoutSec $TimeoutSec -LogPath $LogPath -ChildEnvironment $superEnv
        if ($ac.ExitCode -ne 0) { throw "KALDI. Takas veritabani acilmadi. Canli ad degismedi." }
        $created = $true
        $liste = Invoke-MdrmNative -FilePath $PgRestore -ArgumentList @("-l", $PlainDump) -TimeoutSec $TimeoutSec -LogPath $LogPath
        if ($liste.ExitCode -ne 0 -or -not $liste.Text) { throw "KALDI. Yedek listesi okunamadi. Canli ad degismedi." }
        $uzantiArg = @("-s", "-m", "mdorm.acl")
        if ($AclDosya) { $uzantiArg += $AclDosya }
        $uzantiRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList $uzantiArg -TimeoutSec 30 -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
        if ($uzantiRaw.ExitCode -ne 0) { throw "KALDI. Uzanti kumesi ozet veya izin listesi disi. Kurulmadi." }
        foreach ($ext in @($uzantiRaw.Text -split "`n")) {
            if (-not $ext.Trim()) { continue }
            $uz = Invoke-MdrmNative -FilePath $Psql -ArgumentList @("-h","127.0.0.1","-p",[string]$Port,"-U","mdorm_bootstrap","-d",$side,"-v","ON_ERROR_STOP=1","-c","CREATE EXTENSION IF NOT EXISTS $ext") -TimeoutSec $TimeoutSec -LogPath $LogPath -ChildEnvironment $superEnv
            if ($uz.ExitCode -ne 0) { throw "KALDI. Takas uzantisi acilmadi. Canli ad degismedi." }
        }
        $filtered = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.restore_copy","filter-list") -StdinText ([string]$liste.Text) -TimeoutSec 60 -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
        if ($filtered.ExitCode -ne 0 -or -not $filtered.Text) { throw "KALDI. Yedek listesi suzulmedi. Canli ad degismedi." }
        $listPath = Join-Path (Split-Path -Parent $PlainDump) "yerinde-geri.list"
        [void][IO.File]::WriteAllText($listPath, [string]$filtered.Text, $utf8)
        [void][IO.File]::AppendAllText($LogPath, ("pg_restore -h 127.0.0.1 -p " + $Port + " -d " + $side + "`n"), $utf8)
        $yukle = Invoke-MdrmNative -FilePath $PgRestore -ArgumentList @("-h","127.0.0.1","-p",[string]$Port,"-U","mdorm_owner","-d",$side,"--exit-on-error","--no-owner","--no-privileges","-L",$listPath,$PlainDump) -TimeoutSec $TimeoutSec -LogPath $LogPath -ChildEnvironment $ownerEnv
        if ($yukle.ExitCode -ne 0) { throw "KALDI. pg_restore hata verdi. Gunluk: pg-restore.log. Uygulama baslatilmadi." }
        if (-not (Test-Path -LiteralPath $GrantSql)) { throw "KALDI. 02_grant_app.sql yok. Yetki yazilmadi. ESIT denmedi." }
        if (-not $OwnerUrl) { throw "KALDI. Sahip baglantisi yok. Yetki yazilmadi. ESIT denmedi." }
        $yetkiGirdi = @{ owner_url = [string]$OwnerUrl; app_url = [string]$AppUrl; database = $side; sql = [string]$GrantSql } | ConvertTo-Json -Compress
        $denetim = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.grants import apply_grant_file, grant_report_database; from mdorm.machine_io import read_json_stdin, write_json; raw=read_json_stdin(); apply_grant_file(raw['owner_url'], raw['database'], raw['sql']); write_json(grant_report_database(raw['app_url'], raw['database'], open(raw['sql'], encoding='utf-8').read()))") -StdinText $yetkiGirdi -TimeoutSec $TimeoutSec -LogPath $LogPath -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
        if ($denetim.ExitCode -ne 0 -or -not $denetim.Text) { throw "KALDI. Uygulama rolu okunamadi. ESIT denmedi." }
        $grantSonuc = $denetim.Text | ConvertFrom-Json
        if (-not $grantSonuc.uygun) { throw ("KALDI. " + [string]$grantSonuc.kod + ". Uygulama rolu baglanamadi veya okuyamadi. ESIT denmedi.") }
        $sql = Invoke-MdrmNative -FilePath $PgRestore -ArgumentList @("-f", $SqlPath, $PlainDump) -TimeoutSec $TimeoutSec -LogPath $LogPath
        if ($sql.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $SqlPath)) { throw "KALDI. Geri alma SQL dosyasi yazilmadi. Canli ad degismedi." }
        $sonuc = New-Object psobject -Property @{ ExitCode = 0; Side = $side; Text = $SqlPath }
        return $sonuc
    } catch {
        if ($created) {
            try { Invoke-MdrmDropSwapDatabase -Psql $Psql -Port $Port -Side $side -SuperPassword $SuperPassword -LogPath $LogPath -TimeoutSec $TimeoutSec } catch { }
        }
        throw
    }
}

function Remove-MdrmPlainDump {
    param([Parameter(Mandatory = $true)][string]$Directory)
    if (-not (Test-Path -LiteralPath $Directory)) { return }
    $files = New-Object System.Collections.Generic.List[string]
    foreach ($ad in @("yerinde-geri.dump", "yerinde-geri.sql", "yerinde-geri.list")) {
        $fixed = Join-Path $Directory $ad
        if (Test-Path -LiteralPath $fixed) { [void]$files.Add($fixed) }
    }
    Get-ChildItem -LiteralPath $Directory -Filter "geri-*.dump" -File -ErrorAction SilentlyContinue | ForEach-Object { [void]$files.Add($_.FullName) }
    foreach ($plain in $files) {
        if (Test-MdrmWindows) {
            $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
            $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($plain, "/inheritance:r", "/grant:r", "${user}:(F)")
        }
        $stream = [IO.File]::Open($plain, [IO.FileMode]::Open, [IO.FileAccess]::Write)
        try {
            $bos = New-Object byte[] 4096
            $stream.Write($bos, 0, $bos.Length)
            $stream.Flush()
        } finally { [void]$stream.Close() }
        Remove-Item -LiteralPath $plain -Force
        if (Test-Path -LiteralPath $plain) { throw "Sifresiz dokum silinemedi." }
    }
}

function Import-MdrmBackupKey {
    throw "Anahtar ortam değişkenine yazılmaz. Read-MdrmKeyBytes stdin ile aktarır."
}

function Invoke-MdrmPolicy {
    param(
        [Parameter(Mandatory = $true)][string]$WorkspaceRoot,
        [Parameter(Mandatory = $true)][string]$InstallRoot,
        [int]$Port = 0,
        [switch]$Explicit,
        [switch]$Remove
    )
    $staging = Get-MdrmPackageRoot
    $listen = (Get-MdrmListeningPorts) -join ","
    $explicitText = "false"
    if ($Explicit) { $explicitText = "true" }
    $args = @(
        "-m", "mdorm.install_policy",
        "--workspace", $WorkspaceRoot,
        "--install-root", $InstallRoot,
        "--explicit", $explicitText,
        "--listening", $listen
    )
    if ($Remove) { $args += "--remove" }
    else {
        $args += @("--staging", $staging, "--port", "$Port")
    }
    $venv = Join-Path $InstallRoot ".venv\Scripts\python.exe"
    $politikaOrtam = @{ PYTHONPATH = $staging; PYTHONNOUSERSITE = "1" }
    if (Test-Path -LiteralPath $venv) { $mdrmNative = Invoke-MdrmNative -FilePath $venv -ArgumentList (@("-s") + $args) -ChildEnvironment $politikaOrtam }
    else { $mdrmNative = Invoke-MdrmNative -FilePath (Resolve-MdrmNativePath -FilePath "py") -ArgumentList (@("-3.12") + $args) -ChildEnvironment $politikaOrtam }
    if ($mdrmNative.ExitCode -ne 0) { throw "Kurulum ilkesi reddetti. Yazma yapılmadı." }
}

function Get-MdrmPathChain {
    param([Parameter(Mandatory = $true)][string]$Path)
    $records = New-Object System.Collections.Generic.List[object]
    $current = [IO.Path]::GetFullPath($Path)
    while ($current) {
        $exists = Test-Path -LiteralPath $current
        $reparse = $false
        if ($exists) {
            $item = Get-Item -LiteralPath $current -Force
            $reparse = [bool]($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
        }
        [void]$records.Add(@{ path = $current; exists = [bool]$exists; reparse = [bool]$reparse })
        $parent = Split-Path -Path $current -Parent
        if (-not $parent -or $parent -eq $current) { break }
        $current = $parent
    }
    return $records
}

function Invoke-MdrmPathGuard {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][string]$Root
    )
    $payload = @{ path = $Path; root = $Root; chain = @(Get-MdrmPathChain $Path) } | ConvertTo-Json -Compress -Depth 6
    $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-c","import json,sys; from mdorm.cutover import guard_transition_path; from mdorm.machine_io import read_json_stdin, write_json; write_json(guard_transition_path(read_json_stdin()))") -StdinText $payload -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Yol kapısı kapanmış. İşlem yok." }
    $plan = $raw.Text | ConvertFrom-Json
    if (-not $plan.uygun) { throw $plan.mesaj }
}

function Import-MdrmSecretEnv {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [string[]]$Only = @(),
        [string[]]$Skip = @("MDORM_BACKUP_KEY")
    )
    if (-not (Test-Path -LiteralPath $Path)) { throw "Sır dosyası yok. Oturuma yazılmadı." }
    Get-Content -LiteralPath $Path | ForEach-Object {
        if ($_ -match "^([^=]+)=(.*)$") {
            $name = $Matches[1]
            if ($Skip -contains $name) { return }
            if ($Only.Count -gt 0 -and ($Only -notcontains $name)) { return }
            Push-MdrmCallerEnv -Name $name -Value $Matches[2]
        }
    }
}

function Push-MdrmCallerEnv {
    param([Parameter(Mandatory = $true)][string]$Name, [AllowEmptyString()][string]$Value)
    if (-not $script:MdrmCallerEnv) { $script:MdrmCallerEnv = @{} }
    if (-not $script:MdrmCallerEnv.ContainsKey($Name)) {
        if (Test-Path "Env:$Name") { $script:MdrmCallerEnv[$Name] = [string](Get-Item "Env:$Name").Value }
        else { $script:MdrmCallerEnv[$Name] = $null }
    }
    Set-Item -Path "Env:$Name" -Value $Value
}

function Restore-MdrmCallerEnv {
    if (-not $script:MdrmCallerEnv) { return }
    foreach ($name in @($script:MdrmCallerEnv.Keys)) {
        if ($null -eq $script:MdrmCallerEnv[$name]) { Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue }
        else { Set-Item -Path "Env:$name" -Value ([string]$script:MdrmCallerEnv[$name]) }
    }
    $script:MdrmCallerEnv = @{}
}

function Clear-MdrmTransitionSecrets {
    foreach ($name in @(
        "PGPASSWORD",
        "MDORM_PG_SUPER_PASSWORD",
        "MDORM_BACKUP_KEY",
        "MDORM_DB_OWNER_PASSWORD",
        "MDORM_DB_APP_PASSWORD",
        "MDORM_BACKUP_IN",
        "MDORM_BACKUP_OUT",
        "MDORM_DATABASE_URL",
        "MDORM_DATABASE_URL_OWNER",
        "MDORM_MIGRATION_MODE",
        "MDORM_MIGRATION_DATABASE",
        "MDORM_MIGRATION_PORT",
        "MDORM_MIGRATION_DATA_DIRECTORY",
        "MDORM_RETARGET_DATABASE"
    )) {
        Remove-Item -Path "Env:$name" -ErrorAction SilentlyContinue
    }
}

function Assert-MdrmOwnProcess {
    param(
        [Parameter(Mandatory = $true)][int]$ProcessId,
        [Parameter(Mandatory = $true)][string]$InstallRoot
    )
    if ($ProcessId -eq 3884) { throw "PID 3884 korunur. Durdurulmadı." }
    $proc = Get-CimInstance -Query "SELECT ProcessId, ExecutablePath FROM Win32_Process WHERE ProcessId = $([int]$ProcessId)" -ErrorAction Stop
    if (-not $proc -or -not $proc.ExecutablePath) { throw "Süreç yolu okunamadı. Durdurulmadı." }
    $root = [IO.Path]::GetFullPath($InstallRoot).TrimEnd('\') + '\'
    $exe = [IO.Path]::GetFullPath($proc.ExecutablePath)
    if ($exe.Equals("C:\BPCLM", [StringComparison]::OrdinalIgnoreCase) -or $exe.StartsWith("C:\BPCLM\", [StringComparison]::OrdinalIgnoreCase)) { throw "C:\BPCLM durdurulmaz." }
    if (-not $exe.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) {
        throw "PID proje kökünün dışında. Durdurulmadı."
    }
}

function Invoke-MdrmWeb {
    param(
        [Parameter(Mandatory = $true)][string]$Uri,
        [string]$OutFile
    )
    $allowed = @(
        "https://get.enterprisedb.com/postgresql/postgresql-16.15-5-windows-x64-binaries.zip",
        "https://get.enterprisedb.com/postgresql/postgresql-16.15-5-windows-x64-binaries.zip.sha256"
    )
    if ($allowed -notcontains $Uri) { throw "İndirme adresi sabit resmi arşiv değil." }
    $previous = $ProgressPreference
    $ProgressPreference = "SilentlyContinue"
    try {
        # Windows PowerShell 5.1, Aralık 2025 güncellemesinden sonra -UseBasicParsing
        # olmadan güvenlik sorusu sorar. Etkileşimsiz kipte bu soru
        # "Read and Prompt functionality is not available" hatasına döner.
        # UseBasicParsing TLS doğrulamasını kapatmaz.
        if ($OutFile) {
            Invoke-WebRequest -Uri $Uri -OutFile $OutFile -UseBasicParsing
            return
        }
        return Invoke-WebRequest -Uri $Uri -UseBasicParsing
    } finally {
        $ProgressPreference = $previous
    }
}

function Invoke-MdrmPgPlan {
    param([Parameter(Mandatory = $true)]$Facts)
    $json = $Facts | ConvertTo-Json -Compress -Depth 4
    $previousEncoding = $OutputEncoding
    $previousIo = $env:PYTHONIOENCODING
    try {
        # Yalnız bu süreç borusu. Makine yerel ayarı değişmez.
        $OutputEncoding = New-Object System.Text.UTF8Encoding $false
        $env:PYTHONIOENCODING = "utf-8"
        $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.pg_bootstrap","plan") -StdinText $json -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    } finally {
        $OutputEncoding = $previousEncoding
        if ($null -eq $previousIo) {
            Remove-Item Env:PYTHONIOENCODING -ErrorAction SilentlyContinue
        } else {
            $env:PYTHONIOENCODING = $previousIo
        }
    }
    if ($raw.ExitCode -ne 0 -and -not $raw.Text) { throw "PostgreSQL devam kararı okunamadı." }
    if (-not $raw.Text) { throw "PostgreSQL devam kararı okunamadı." }
    return ($raw.Text | ConvertFrom-Json)
}

function Resolve-MdrmSplit {
    param(
        [Parameter(Mandatory = $true)][string]$RuntimeRoot,
        [Parameter(Mandatory = $true)][string]$PgRoot
    )
    if (-not $RuntimeRoot -or -not $PgRoot) { throw "RuntimeRoot ve PgRoot birlikte verilmelidir. Varsayılan kök yazılmaz." }
    if ($env:MDORM_RUNTIME_ROOT -and ($env:MDORM_RUNTIME_ROOT -ne $RuntimeRoot)) { throw "MDORM_RUNTIME_ROOT parametreyle çelişiyor. Yazılmadı." }
    if ($env:MDORM_PG_ROOT -and ($env:MDORM_PG_ROOT -ne $PgRoot)) { throw "MDORM_PG_ROOT parametreyle çelişiyor. Yazılmadı." }
    Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
    $python = Get-MdrmChosenPython
    $payload = @{
        runtime_root = $RuntimeRoot
        pg_root = $PgRoot
        script_root = (Get-MdrmPackageRoot)
        env_runtime_root = [string]$env:MDORM_RUNTIME_ROOT
        env_pg_root = [string]$env:MDORM_PG_ROOT
        runtime_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path $RuntimeRoot "pgdata"))
        runtime_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path $RuntimeRoot "pgsql"))
        pg_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path $PgRoot "pgdata"))
        pg_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path $PgRoot "pgsql"))
        runtime_chain = @(Get-MdrmPathChain $RuntimeRoot)
        pg_chain = @(Get-MdrmPathChain $PgRoot)
    } | ConvertTo-Json -Compress -Depth 6
    $previousEncoding = $OutputEncoding
    try {
        $OutputEncoding = New-Object System.Text.UTF8Encoding $false
        $raw = Invoke-MdrmNative -FilePath $python -ArgumentList @("-s","-m","mdorm.roots","plan") -StdinText $payload -ChildEnvironment @{ PYTHONPATH = $RuntimeRoot }
    } finally { $OutputEncoding = $previousEncoding }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Kök ayrımı kapandı. Yazılmadı." }
    $split = $raw.Text | ConvertFrom-Json
    if (-not $split.uygun -or $split.pg_yazilir) { throw $split.mesaj }
    return $split
}

function Write-MdrmProvaEnvanter {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][int]$LokasyonSayisi,
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$LokasyonKodlari,
        [Parameter(Mandatory = $true)][int]$OrgSayisi,
        [Parameter(Mandatory = $true)][AllowEmptyString()][string]$OrgKodlari,
        [Parameter(Mandatory = $true)][string]$PythonExe,
        [switch]$PyLauncher
    )
    $payload = @{
        yol = $Path
        lokasyon_sayisi = $LokasyonSayisi
        lokasyon_kodlari = $LokasyonKodlari
        org_sayisi = $OrgSayisi
        org_kodlari = $OrgKodlari
    } | ConvertTo-Json -Compress
    if ($PyLauncher) { throw "py başlatıcısı kullanılmaz. Kurulum .venv python.exe gerekir." }
    $raw = Invoke-MdrmNative -FilePath $PythonExe -ArgumentList @("-s","-m","mdorm.yerinde","prova-yaz") -StdinText $payload -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot); PYTHONNOUSERSITE = "1" }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Prova JSON dosyasına bos_kapsam yazılamadı." }
    $yazildi = $raw.Text | ConvertFrom-Json
    if (-not $yazildi.uygun) { throw $yazildi.mesaj }
}

function Resolve-MdrmSplitRoot {
    param([Parameter(Mandatory = $true)][string]$InstallRoot)
    if (-not $InstallRoot) { throw "InstallRoot yok. Varsayılan kök yazılmaz." }
    $root = [IO.Path]::GetFullPath($InstallRoot)
    $manifest = Join-Path $root "install-manifest.json"
    $secret = Join-Path $root "secrets\mdorm-dev.env"
    if (-not (Test-Path -LiteralPath $secret)) { throw "Sır dosyası kurulum kökünde yok." }
    return @{
        runtime_root = $root
        manifest = $manifest
        secret_file = $secret
    }
}

function Resolve-MdrmUpgradeSplit {
    param(
        [Parameter(Mandatory = $true)][string]$RuntimeRoot,
        [Parameter(Mandatory = $true)][string]$PgRoot
    )
    if (-not $RuntimeRoot -or -not $PgRoot) { throw "RuntimeRoot ve PgRoot birlikte verilmelidir. Varsayılan kök yazılmaz." }
    Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
    $package = Get-MdrmPackageRoot
    $payload = @{
        runtime_root = $RuntimeRoot
        pg_root = $PgRoot
        script_root = $package
        runtime_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path $RuntimeRoot "pgdata"))
        runtime_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path $RuntimeRoot "pgsql"))
        pg_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path $PgRoot "pgdata"))
        pg_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path $PgRoot "pgsql"))
        runtime_chain = @(Get-MdrmPathChain $RuntimeRoot)
        pg_chain = @(Get-MdrmPathChain $PgRoot)
    } | ConvertTo-Json -Compress -Depth 6
    $previousEncoding = $OutputEncoding
    try {
        $OutputEncoding = New-Object System.Text.UTF8Encoding $false
        $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.roots","upgrade") -StdinText $payload -ChildEnvironment @{ PYTHONPATH = $package }
    } finally { $OutputEncoding = $previousEncoding }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Kök ayrımı kapandı. Yazılmadı." }
    $split = $raw.Text | ConvertFrom-Json
    if (-not $split.uygun -or $split.pg_yazilir) { throw $split.mesaj }
    return $split
}

function Assert-MdrmUpgradeWrite {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)]$Split
    )
    $package = Get-MdrmPackageRoot
    $payload = @{
        runtime_root = [string]$Split.runtime_root
        pg_root = [string]$Split.pg_root
        path = $Path
        script_root = $package
        runtime_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path ([string]$Split.runtime_root) "pgdata"))
        runtime_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path ([string]$Split.runtime_root) "pgsql"))
        pg_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path ([string]$Split.pg_root) "pgdata"))
        pg_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path ([string]$Split.pg_root) "pgsql"))
        runtime_chain = @(Get-MdrmPathChain ([string]$Split.runtime_root))
        pg_chain = @(Get-MdrmPathChain ([string]$Split.pg_root))
    } | ConvertTo-Json -Compress -Depth 6
    Set-MdrmInstallPython -RuntimeRoot ([string]$Split.runtime_root)
    $raw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.roots","upgrade-write") -StdinText $payload -ChildEnvironment @{ PYTHONPATH = $package }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Yazma kurulum kökünün dışında. Dosya yazılmadı." }
    $decision = $raw.Text | ConvertFrom-Json
    if (-not $decision.uygun) { throw $decision.mesaj }
}

function Assert-MdrmRuntimeWrite {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)]$Split
    )
    $python = Join-Path ([string]$Split.runtime_root) ".venv\Scripts\python.exe"
    $payload = @{
        runtime_root = [string]$Split.runtime_root
        pg_root = [string]$Split.pg_root
        path = $Path
        script_root = (Get-MdrmPackageRoot)
        runtime_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path ([string]$Split.runtime_root) "pgdata"))
        runtime_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path ([string]$Split.runtime_root) "pgsql"))
        pg_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path ([string]$Split.pg_root) "pgdata"))
        pg_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path ([string]$Split.pg_root) "pgsql"))
        runtime_chain = @(Get-MdrmPathChain ([string]$Split.runtime_root))
        pg_chain = @(Get-MdrmPathChain ([string]$Split.pg_root))
    } | ConvertTo-Json -Compress -Depth 6
    $raw = Invoke-MdrmNative -FilePath $python -ArgumentList @("-m","mdorm.roots","write") -StdinText $payload -ChildEnvironment @{ PYTHONPATH = [string]$Split.runtime_root }
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Yazma runtime kökünün dışında. Dosya yazılmadı." }
    $decision = $raw.Text | ConvertFrom-Json
    if (-not $decision.uygun) { throw $decision.mesaj }
}

function Get-MdrmScalarText {
    param($Value)
    if ($null -eq $Value) { return "" }
    $base = $Value
    if ($Value -is [System.Management.Automation.PSObject]) { $base = $Value.PSObject.BaseObject }
    if ($null -eq $base -or -not ($base -is [string])) { return "" }
    $text = [string]::Copy($base)
    if ($text.EndsWith("`n")) { $text = $text.Substring(0, $text.Length - 1) }
    if ($text.EndsWith("`r")) { $text = $text.Substring(0, $text.Length - 1) }
    return $text
}

function Get-MdrmStopModules {
    return @(
        "mdorm/__init__.py",
        "mdorm/tool_pin.py",
        "mdorm/roots.py",
        "mdorm/process_tree.py",
        "mdorm/install_policy.py",
        "mdorm/machine_io.py",
        "deploy/windows/Durdur-MDORM.ps1",
        "deploy/windows/Mdrm-Ortak.ps1"
    )
}

function Assert-MdrmToolHash {
    param([Parameter(Mandatory = $true)][string]$ToolRoot)
    $init = [IO.File]::ReadAllText((Join-Path $ToolRoot "mdorm\__init__.py"))
    if ($init -notmatch '__version__\s*=\s*"([0-9A-Za-z._-]+)"') { throw "Araç sürümü okunamadı. Runtime koduna düşülmedi." }
    $overlayPath = Join-Path $ToolRoot ("deploy\windows\overlay-" + $Matches[1] + ".sha256")
    if (-not (Test-Path -LiteralPath $overlayPath)) { throw "Araç özeti yok. Runtime koduna düşülmedi." }
    $expected = @{}
    foreach ($line in [IO.File]::ReadAllLines($overlayPath)) {
        if ($line -match "^([0-9a-fA-F]{64})  (.+)$") { $expected[$Matches[2].Replace("\", "/")] = $Matches[1].ToLower() }
    }
    foreach ($rel in Get-MdrmStopModules) {
        if (-not $expected.ContainsKey($rel)) { throw "Araç özetinde yok: $rel. Runtime koduna düşülmedi." }
        $path = Join-Path $ToolRoot ($rel.Replace("/", "\"))
        if (-not (Test-Path -LiteralPath $path)) { throw "Araç dosyası yok: $rel. Runtime koduna düşülmedi." }
        $actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLower()
        if ($actual -ne $expected[$rel]) { throw "Araç özeti uyuşmuyor: $rel. Runtime koduna düşülmedi." }
    }
}

function Set-MdrmPyStart {
    param(
        [Parameter(Mandatory = $true)]$Psi,
        [Parameter(Mandatory = $true)]$PyCommand,
        [Parameter(Mandatory = $true)][string]$Arguments
    )
    $source = [string]$PyCommand
    if ($PyCommand -isnot [string]) { $source = [string]$PyCommand.Source }
    $ext = [IO.Path]::GetExtension($source).ToLower()
    if ($ext -eq ".cmd" -or $ext -eq ".bat") {
        $comspec = [string]$env:ComSpec
        if (-not $comspec) {
            if ($env:SystemRoot) { $comspec = Join-Path $env:SystemRoot "System32\cmd.exe" }
            else { $comspec = "cmd.exe" }
        }
        $comspec = Resolve-MdrmNativePath -FilePath $comspec
        $Psi.FileName = $comspec
        $quoted = '"' + $source.Replace('"', '') + '"'
        $Psi.Arguments = "/d /s /c $quoted $Arguments"
        return
    }
    $Psi.FileName = $source
    $Psi.Arguments = $Arguments
}

function Invoke-MdrmPinned {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory = $true, Position = 0, ValueFromPipeline = $false, ValueFromPipelineByPropertyName = $false)][string]$ToolRoot,
        [Parameter(Mandatory = $true, Position = 1, ValueFromPipeline = $false, ValueFromPipelineByPropertyName = $false)][string]$RuntimeRoot,
        [Parameter(Mandatory = $true, Position = 2, ValueFromPipeline = $false, ValueFromPipelineByPropertyName = $false)][string]$Module,
        [Parameter(Position = 3, ValueFromPipeline = $false, ValueFromPipelineByPropertyName = $false)][string]$Argument,
        [Parameter(Mandatory = $true, ValueFromPipeline = $true, ValueFromPipelineByPropertyName = $false)][AllowEmptyString()][string]$Payload
    )
    begin {
        $pieces = New-Object System.Collections.Generic.List[string]
    }
    process {
        [void]$pieces.Add([string]$Payload)
    }
    end {
        if ($pieces.Count -ne 1 -or -not $pieces[0]) { throw "Durdurma girdisi bir kez ve skaler metin olarak gelmelidir. Runtime koduna düşülmedi." }
        if ($Module -ne "mdorm.roots" -and $Module -ne "mdorm.process_tree") { throw "Dış araç yalnız durdurma modüllerini yükler." }
        $launcher = [IO.Path]::GetFullPath((Join-Path $ToolRoot "mdorm\tool_pin.py"))
        if ($launcher -match '[\s"]') { throw "Araç yolu boşluk içeriyor. Runtime koduna düşülmedi." }
        if (-not (Test-Path -LiteralPath $launcher)) { throw "Araç başlatıcısı yok. Runtime koduna düşülmedi." }
        $pyPath = ""
        try { $pyPath = Resolve-MdrmNativePath -FilePath "py" } catch { $pyPath = "" }
        if (-not $pyPath) { throw "py -3.12 yok. Runtime Python'una düşülmedi." }
        $runtimePython = Join-Path $RuntimeRoot ".venv\Scripts\python.exe"
        if ((Test-Path -LiteralPath $runtimePython) -and ([IO.Path]::GetFullPath($pyPath) -eq [IO.Path]::GetFullPath($runtimePython))) {
            throw "py runtime sanal ortamına çözüldü. Runtime koduna düşülmedi."
        }
        $code = 1
        $stdout = ""
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        Set-MdrmPyStart -Psi $psi -PyCommand $pyPath -Arguments "-3.12 -P $launcher"
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        [void]$psi.EnvironmentVariables.Remove("PYTHONPATH")
        [void]$psi.EnvironmentVariables.Remove("VIRTUAL_ENV")
        $psi.EnvironmentVariables["PYTHONSAFEPATH"] = "1"
        $psi.EnvironmentVariables["MDORM_TOOL_ROOT"] = [IO.Path]::GetFullPath($ToolRoot)
        $psi.EnvironmentVariables["MDORM_RUNTIME_ROOT"] = [IO.Path]::GetFullPath($RuntimeRoot)
        $psi.EnvironmentVariables["MDORM_PINNED_MODULE"] = $Module
        if ($Argument) { $psi.EnvironmentVariables["MDORM_PINNED_ARGV"] = $Argument } else { [void]$psi.EnvironmentVariables.Remove("MDORM_PINNED_ARGV") }
        $utf8 = [System.Text.UTF8Encoding]::new($false)
        $proc = Start-MdrmStdinProcess -StartInfo $psi -StdinBytes ($utf8.GetBytes([string]$pieces[0]))
        $outReader = New-Object System.IO.StreamReader($proc.StandardOutput.BaseStream, $utf8)
        $errReader = New-Object System.IO.StreamReader($proc.StandardError.BaseStream, $utf8)
        $stdout = $outReader.ReadToEnd()
        $stderr = $errReader.ReadToEnd()
        [void]$proc.WaitForExit()
        $code = [int]$proc.ExitCode
        if ($stderr) { [Console]::Error.Write($stderr) }
        $sonuc = New-Object psobject -Property @{ ExitCode = $code; Text = [string]$stdout }
        [void]($sonuc | Add-Member -MemberType ScriptMethod -Name ToString -Value { return [string]$this.Text } -Force)
        return $sonuc
    }
}

function Save-MdrmLaunchPort {
    param(
        [Parameter(Mandatory = $true)][string]$RuntimeRoot,
        [Parameter(Mandatory = $true)][int]$Port,
        [Parameter(Mandatory = $true)][int]$ManifestPort,
        [Parameter(Mandatory = $true)][string]$ManifestRoot,
        $YerindeManifest = $null,
        [switch]$OncekiCanli
    )
    $pyPath = ""
    try { $pyPath = Resolve-MdrmNativePath -FilePath "py" } catch { $pyPath = "" }
    if (-not $pyPath) { throw "py -3.12 yok. Süreç açılmadı." }
    $runtimePython = Join-Path $RuntimeRoot ".venv\Scripts\python.exe"
    if ((Test-Path -LiteralPath $runtimePython) -and ([IO.Path]::GetFullPath($pyPath) -eq [IO.Path]::GetFullPath($runtimePython))) {
        throw "py runtime sanal ortamına çözüldü. Süreç açılmadı."
    }
    $payloadObj = @{ asama = "baslangic"; manifest_port = $ManifestPort; istenen_port = $Port; manifest_kok = $ManifestRoot; runtime_kok = $RuntimeRoot; onceki_canli = [bool]$OncekiCanli }
    if ($null -ne $YerindeManifest) {
        $payloadObj.manifest = @{ yerinde_yukseltme = $true; yerinde_onay = [string]$YerindeManifest.yerinde_onay; port = $Port; veritabani = "mdorm_dev"; kok = [string]$YerindeManifest.kok; yerinde_prova_sha = [string]$YerindeManifest.yerinde_prova_sha }
    }
    $payload = $payloadObj | ConvertTo-Json -Compress -Depth 5
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    Set-MdrmPyStart -Psi $psi -PyCommand $pyPath -Arguments "-3.12 -P -m mdorm.process_tree"
    $psi.UseShellExecute = $false
    $psi.CreateNoWindow = $true
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.EnvironmentVariables["PYTHONPATH"] = (Get-MdrmPackageRoot)
    [void]$psi.EnvironmentVariables.Remove("VIRTUAL_ENV")
    $psi.EnvironmentVariables["PYTHONSAFEPATH"] = "1"
    $utf8 = [System.Text.UTF8Encoding]::new($false)
    $proc = Start-MdrmStdinProcess -StartInfo $psi -StdinBytes ($utf8.GetBytes([string]$payload))
    $stdout = (New-Object System.IO.StreamReader($proc.StandardOutput.BaseStream, $utf8)).ReadToEnd()
    [void]$proc.WaitForExit()
    $cikis = [int]$proc.ExitCode
    if ($cikis -ne 0 -or -not $stdout) { throw "Başlangıç portu kabul edilmedi. Süreç açılmadı." }
    $plan = $stdout | ConvertFrom-Json
    if (-not $plan.uygun -or -not $plan.metin) { throw $plan.mesaj }
    $run = Join-Path $RuntimeRoot "run"
    if (-not (Test-Path -LiteralPath $run)) { New-Item -ItemType Directory -Path $run | Out-Null }
    $final = Join-Path $run "app.launch"
    $tmp = Join-Path $run ("app.launch." + [guid]::NewGuid().ToString("N") + ".tmp")
    [void][IO.File]::WriteAllText($tmp, [string]$plan.metin, $utf8)
    $written = [IO.File]::ReadAllText($tmp, $utf8)
    if ($written -ne [string]$plan.metin) {
        Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        throw "Başlangıç kaydı doğrulanamadı. Süreç açılmadı."
    }
    if (Test-Path -LiteralPath $final) { Remove-Item -LiteralPath $final -Force }
    [void][IO.File]::Move($tmp, $final)
    $again = [IO.File]::ReadAllText($final, $utf8)
    if ($again -ne [string]$plan.metin) {
        Remove-Item -LiteralPath $final -Force -ErrorAction SilentlyContinue
        throw "Başlangıç kaydı yerinde doğrulanamadı. Süreç açılmadı."
    }
}

function Resolve-MdrmStopRecovery {
    param(
        [Parameter(Mandatory = $true)][string]$RuntimeRoot,
        [Parameter(Mandatory = $true)][string]$PgRoot,
        [Parameter(Mandatory = $true)][string]$ToolRoot
    )
    if (-not $RuntimeRoot -or -not $PgRoot -or -not $ToolRoot) { throw "Runtime, PG ve araç kökü birlikte gerekir." }
    Assert-MdrmToolHash -ToolRoot $ToolRoot
    Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
    $python = Get-MdrmChosenPython
    $manifestPath = Join-Path $RuntimeRoot "install-manifest.json"
    if (-not (Test-Path -LiteralPath $manifestPath)) { throw "Manifest yok. Durdurulmadı." }
    $manifest = (Read-MdrmUtf8Text -Path $manifestPath) | ConvertFrom-Json
    if (-not $manifest.kok -or -not $manifest.port) { throw "Manifest kökü veya portu yok. Durdurulmadı." }
    $payload = @{
        amac = "durdur"
        runtime_root = $RuntimeRoot
        pg_root = $PgRoot
        script_root = $ToolRoot
        env_runtime_root = [string]$env:MDORM_RUNTIME_ROOT
        env_pg_root = [string]$env:MDORM_PG_ROOT
        runtime_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path $RuntimeRoot "pgdata"))
        runtime_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path $RuntimeRoot "pgsql"))
        pg_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path $PgRoot "pgdata"))
        pg_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path $PgRoot "pgsql"))
        tool_has_pgdata = [bool](Test-Path -LiteralPath (Join-Path $ToolRoot "pgdata"))
        tool_has_pgsql = [bool](Test-Path -LiteralPath (Join-Path $ToolRoot "pgsql"))
        runtime_chain = @(Get-MdrmPathChain $RuntimeRoot)
        pg_chain = @(Get-MdrmPathChain $PgRoot)
        tool_chain = @(Get-MdrmPathChain $ToolRoot)
        manifest_root = [string]$manifest.kok
        manifest_port = [int]$manifest.port
        runtime_python = $python
    } | ConvertTo-Json -Compress -Depth 6
    $raw = $payload | Invoke-MdrmPinned -ToolRoot $ToolRoot -RuntimeRoot $RuntimeRoot -Module "mdorm.roots" -Argument "durdur"
    if ($raw.ExitCode -ne 0 -or -not $raw.Text) { throw "Dış durdurma kökü kapandı. Runtime koduna düşülmedi." }
    $split = $raw.Text | ConvertFrom-Json
    if (-not $split.uygun -or $split.kod -ne "DURDURMA" -or $split.pg_yazilir) { throw $split.mesaj }
    return $split
}

function Protect-MdrmDirectory {
    param([Parameter(Mandatory = $true)][string]$Path)
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/inheritance:r")
    $mdrmNative = Invoke-MdrmNative -FilePath "icacls.exe" -ArgumentList @($Path, "/grant:r", "${env:USERNAME}:(OI)(CI)F")
    if ($mdrmNative.ExitCode -ne 0) { throw "Sır klasörünün erişim listesi yazılamadı." }
}
