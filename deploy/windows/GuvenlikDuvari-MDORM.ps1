# Tek kural: MDORM-8741-SirketAgi. Baska kurala dokunulmaz.
param(
    [ValidateSet("Ekle", "Kaldir")][string]$Islem = "Ekle",
    [Parameter(Mandatory = $true)][int]$Port,
    [Parameter(Mandatory = $true)][string]$IzinliAg,
    [Parameter(Mandatory = $true)][string]$Program,
    [Parameter(Mandatory = $true)][string]$KanitDizini
)
$ErrorActionPreference = "Stop"
if ($Port -ne 8741) { throw "Izole kokte gercek guvenlik duvari kurali eklenmez." }
$Kural = "MDORM-8741-SirketAgi"
New-Item -ItemType Directory -Force -Path $KanitDizini | Out-Null
$once = Join-Path $KanitDizini "firewall-onceki.txt"
$sonra = Join-Path $KanitDizini "firewall-sonraki.txt"
$onceMetin = Get-NetFirewallRule -DisplayName $Kural -ErrorAction SilentlyContinue | Format-List DisplayName, Direction, Action, Profile, Enabled | Out-String
$utf8 = New-Object System.Text.UTF8Encoding $false
[void][IO.File]::WriteAllText($once, $onceMetin, $utf8)
if ($Islem -eq "Kaldir") {
    Remove-NetFirewallRule -DisplayName $Kural -ErrorAction SilentlyContinue
} else {
    $var = Get-NetFirewallRule -DisplayName $Kural -ErrorAction SilentlyContinue
    if ($var) { Remove-NetFirewallRule -DisplayName $Kural }
    New-NetFirewallRule -DisplayName $Kural -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -RemoteAddress $IzinliAg -Profile Domain,Private -Program $Program | Out-Null
}
$sonraMetin = Get-NetFirewallRule -DisplayName $Kural -ErrorAction SilentlyContinue | Format-List DisplayName, Direction, Action, Profile, Enabled | Out-String
[void][IO.File]::WriteAllText($sonra, $sonraMetin, $utf8)
Write-Output $Kural
