# Altın aday içe aktarma. DPAPI CurrentUser, çalışan oturum.
# Düz CSV diske yazılmaz. Çözme bellekte kalır ve tampon sıfırlanır.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Dosya,
    [Parameter(Mandatory = $true)][string]$Kok,
    [Parameter(Mandatory = $true)][string]$OturumSahibi
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$kimlik = [System.Security.Principal.WindowsIdentity]::GetCurrent()
$ad = [string]$kimlik.Name
$sid = [string]$kimlik.User.Value
$baskan = New-Object System.Security.Principal.WindowsPrincipal($kimlik)
if ($sid -eq "S-1-5-18" -or $sid.StartsWith("S-1-5-80-") -or $ad -match '\\(SYSTEM|LOCAL SERVICE|NETWORK SERVICE|Administrator)$' -or $baskan.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "DPAPI CurrentUser çalışan oturum sahibi ister. Yönetici veya servis hesabı çözemez."
}
if ($ad -ne $OturumSahibi -and -not $ad.EndsWith("\" + $OturumSahibi)) {
    throw "DPAPI CurrentUser çalışan oturum sahibi ister. Yönetici veya servis hesabı çözemez."
}
$gelenKok = [System.IO.Path]::GetFullPath((Join-Path $Kok "gelen")).TrimEnd('\') + '\'
$tam = [System.IO.Path]::GetFullPath($Dosya)
if (-not $tam.StartsWith($gelenKok, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Dosya gelen klasöründe değil. Satır yazılmadı."
}
if (-not $tam.EndsWith(".csv.dpapi", [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "Dosya adı csv.dpapi olmalıdır. Satır yazılmadı."
}
$kokTam = [System.IO.Path]::GetFullPath($Kok)
$zincir = @($tam, $gelenKok.TrimEnd('\'), $kokTam)
$yuruyen = [System.IO.Path]::GetDirectoryName($tam)
while ($yuruyen -and $yuruyen.StartsWith($kokTam, [System.StringComparison]::OrdinalIgnoreCase)) {
    $zincir += $yuruyen
    $ebeveyn = [System.IO.Path]::GetDirectoryName($yuruyen)
    if ($ebeveyn -eq $yuruyen) { break }
    $yuruyen = $ebeveyn
}
foreach ($halka in $zincir) {
    if (-not (Test-Path -LiteralPath $halka)) { continue }
    $oge = Get-Item -LiteralPath $halka -Force
    if (($oge.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Yeniden ayrıştırma noktası var. İçerik okunmadı."
    }
}
$adDosya = [System.IO.Path]::GetFileName($tam)
$kokAd = $adDosya.Substring(0, $adDosya.Length - ".csv.dpapi".Length)
$klasor = [System.IO.Path]::GetDirectoryName($tam)
$ozetYol = Join-Path $klasor ($adDosya + ".sha256")
$satirYol = Join-Path $klasor ($kokAd + ".satir_sayisi")
$sifreli = [System.IO.File]::ReadAllBytes($tam)
$sha = [System.BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash($sifreli)).Replace("-", "").ToLowerInvariant()
$beklenen = ((Get-Content -LiteralPath $ozetYol -Raw).Trim() -split "\s+")[0].ToLowerInvariant()
if ($sha -ne $beklenen) { throw "Şifreli dosya özeti uyuşmuyor. Satır yazılmadı." }
Add-Type -AssemblyName System.Security
Add-Type -AssemblyName Microsoft.VisualBasic
$acik = $null
$metin = $null
$veri = 0
try {
    $acik = [System.Security.Cryptography.ProtectedData]::Unprotect($sifreli, $null, [System.Security.Cryptography.DataProtectionScope]::CurrentUser)
    $metin = [System.Text.Encoding]::UTF8.GetString($acik)
    $okuyucu = New-Object System.IO.StringReader($metin)
    $ayir = New-Object Microsoft.VisualBasic.FileIO.TextFieldParser($okuyucu)
    $ayir.SetDelimiters(",")
    $ayir.HasFieldsEnclosedInQuotes = $true
    $baslik = $true
    while (-not $ayir.EndOfData) {
        $alan = @($ayir.ReadFields())
        $dolu = $false
        foreach ($hucre in $alan) { if (-not [string]::IsNullOrWhiteSpace([string]$hucre)) { $dolu = $true } }
        if ($baslik) { $baslik = $false; continue }
        if ($dolu) { $veri++ }
    }
    $ayir.Close() | Out-Null
    $beklenenSatir = [int]((Get-Content -LiteralPath $satirYol -Raw).Trim())
    if ($veri -ne $beklenenSatir) { throw "Satır sayısı uyuşmuyor. Satır yazılmadı." }
    $python = Join-Path $Kok ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python)) { throw "Python yok. Satır yazılmadı." }
    $sonuc = Invoke-MdrmNative -FilePath $python -ArgumentList @("-m", "mdorm.cli", "altin-aday", "ice-aktar", "--stdin", "--dosya-ozet", $sha, "--satir-sayisi", "$beklenenSatir") -StdinText $metin -WorkingDirectory $Kok
    if ($sonuc.ExitCode -ne 0) { throw "İçe aktarma kaldi." }
    Write-Output $sonuc.Text
} finally {
    $metin = $null
    if ($null -ne $acik) { [Array]::Clear($acik, 0, $acik.Length) }
    $acik = $null
    [GC]::Collect()
}
