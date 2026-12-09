# Profil altina sertifika. Windows deposuna yazilmaz.
param(
    [Parameter(Mandatory = $true)][string]$SunucuAdi,
    [Parameter(Mandatory = $true)][string]$LanIp,
    [string[]]$DnsAdi = @(),
    [string[]]$IpAdresi = @(),
    [string]$SertifikaPfx = "",
    [Parameter(Mandatory = $true)][string]$RuntimeRoot
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
$python = Get-MdrmChosenPython
$secretDir = Join-Path $env:USERPROFILE "MDORM-STAGE\secrets"
New-Item -ItemType Directory -Force -Path $secretDir | Out-Null
$cert = Join-Path $secretDir "mdorm.crt"
$key = Join-Path $secretDir "mdorm.key"
if ($SertifikaPfx) {
    if (-not (Test-Path -LiteralPath $SertifikaPfx)) { throw "PFX yok." }
    Copy-Item -LiteralPath $SertifikaPfx -Destination (Join-Path $secretDir "kurum.pfx") -Force
    $mdrmNative = Invoke-MdrmNative -FilePath $python -ArgumentList @("-s","-W","ignore:authlib.jose module is deprecated:DeprecationWarning","-m","mdorm.cli","pfx-ayikla","--pfx",$SertifikaPfx,"--profil",$env:USERPROFILE) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($mdrmNative.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $cert) -or -not (Test-Path -LiteralPath $key)) { throw "PFX sertifika ve anahtar olarak ayrilmadi." }
} else {
    $fqdn = ""
    if ($env:USERDNSDOMAIN) {
        $fqdn = $env:COMPUTERNAME + "." + $env:USERDNSDOMAIN
    } else {
        try {
            $giris = [System.Net.Dns]::GetHostEntry($env:COMPUTERNAME)
            if ($giris.HostName -and $giris.HostName -ne $env:COMPUTERNAME) { $fqdn = [string]$giris.HostName }
        } catch { }
        if (-not $fqdn) {
            try {
                $cs = Get-CimInstance -ClassName Win32_ComputerSystem
                if ($cs.Domain -and $cs.Domain -ne "WORKGROUP") { $fqdn = $env:COMPUTERNAME + "." + [string]$cs.Domain }
            } catch { }
        }
    }
    $arg = @("-m", "mdorm.cli", "sertifika", "--sunucu", $SunucuAdi, "--ip", $LanIp, "--profil", $env:USERPROFILE)
    if ($fqdn) { $arg += @("--fqdn", $fqdn) }
    foreach ($ad in @($DnsAdi)) { if ($ad) { $arg += @("--dns", $ad) } }
    foreach ($adres in @($IpAdresi)) { if ($adres) { $arg += @("--ip-ek", $adres) } }
    $mdrmNative = Invoke-MdrmNative -FilePath $python -ArgumentList (@("-s","-W","ignore:authlib.jose module is deprecated:DeprecationWarning") + $arg) -ChildEnvironment @{ PYTHONPATH = (Get-MdrmPackageRoot) }
    if ($mdrmNative.ExitCode -ne 0) { throw "Sertifika yazilmadi." }
}
Protect-MdrmDirectory -Path $secretDir
if (Test-Path -LiteralPath $key) { Protect-MdrmPrivateFile -Path $key }
if (Test-Path -LiteralPath $cert) { Protect-MdrmPrivateFile -Path $cert }
$pfx = Join-Path $secretDir "kurum.pfx"
if (Test-Path -LiteralPath $pfx) { Protect-MdrmPrivateFile -Path $pfx }
Write-Output $cert
