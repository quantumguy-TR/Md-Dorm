# Var olan anahtar dosyasının ACL'ini kapatır. İçerik okunmaz ve yazdırılmaz.
# Yalnız dosyanın sahibi çalıştırabilir.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$AnahtarDosyasi,
    [Parameter(Mandatory = $true)][string]$RuntimeRoot
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
Set-MdrmInstallPython -RuntimeRoot $RuntimeRoot
if (-not (Test-Path -LiteralPath $AnahtarDosyasi)) { throw "Anahtar dosyası yok. İçerik okunmadı." }
Test-MdrmReparseChain -Path $AnahtarDosyasi
$acl = Get-Acl -LiteralPath $AnahtarDosyasi
$owner = $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
$current = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$onarOrtam = @{ PYTHONPATH = (Get-MdrmPackageRoot) }
$onarRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.backupkey","onar") -StdinText (@{ owner_sid = $owner; current_sid = $current } | ConvertTo-Json -Compress) -ChildEnvironment $onarOrtam
if ($onarRaw.ExitCode -ne 0 -or -not $onarRaw.Text) { throw "Anahtar ACL kararı kapandı. py çıkış $onarRaw.ExitCode. İçerik okunmadı." }
$onar = $onarRaw.Text | ConvertFrom-Json
if (-not $onar.uygun) { throw $onar.mesaj }
Protect-MdrmPrivateFile -Path $AnahtarDosyasi
$acl2 = Get-Acl -LiteralPath $AnahtarDosyasi
$aces = @()
foreach ($rule in $acl2.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])) {
    $aces += @{ sid = [string]$rule.IdentityReference.Value; allow = ($rule.AccessControlType.ToString() -eq "Allow"); rights = $rule.FileSystemRights.ToString(); inherited = [bool]$rule.IsInherited }
}
$owner2 = $acl2.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
$aclRaw = Invoke-MdrmNative -FilePath (Get-MdrmChosenPython) -ArgumentList @("-s","-m","mdorm.backupkey","acl") -StdinText (@{ owner_sid = $owner2; current_sid = $current; aces = $aces } | ConvertTo-Json -Compress -Depth 5) -ChildEnvironment $onarOrtam
if ($aclRaw.ExitCode -ne 0 -or -not $aclRaw.Text) { throw "Anahtar ACL doğrulanamadı. py çıkış $aclRaw.ExitCode. İçerik okunmadı." }
$karar = $aclRaw.Text | ConvertFrom-Json
if (-not $karar.uygun) { throw ("Anahtar ACL doğrulanamadı. " + $karar.mesaj) }
Write-Output "Anahtar ACL kapatildi. Icerik okunmadi."
