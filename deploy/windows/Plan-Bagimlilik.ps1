# Salt okunur bağımlılık planı. Hiçbir yazılım kurmaz, hizmet başlatmaz, PATH değiştirmez.
# Host genelindeki PostgreSQL veya RabbitMQ kurulumu bu betikte yoktur.
[CmdletBinding()]
param()
$ErrorActionPreference = "Stop"
Write-Output "MDORM bağımlılık planı. Değişiklik yapılmadı."
. (Join-Path $PSScriptRoot "Mdrm-Ortak.ps1")
$pyPath = ""
try { $pyPath = Resolve-MdrmNativePath -FilePath "py" } catch { $pyPath = "" }
if (-not $pyPath) {
    Write-Output "py yok. Bu, Python'un diskte olmadığı kanıtı değildir. Genel kurulum yapılmadı."
} else {
    $versionRun = Invoke-MdrmNative -FilePath $pyPath -ArgumentList @("-3.12","-c","import sys; print(sys.version.split()[0])")
    $version = $versionRun.Text.Trim()
    Write-Output "py -3.12 sürümü: $version"
    Write-Output "Uygulama bağımlılığı yalnız proje .venv içine kurulur. python3 PATH'te aranmaz."
}
$stage = if ($env:USERPROFILE) { Join-Path $env:USERPROFILE "MDORM-STAGE" } else { "" }
foreach ($path in @($stage, "C:\MDORM", "C:\MDORM-DEV", "C:\MDORMSecure")) {
    if (Test-Path $path) { Write-Output "VAR: $path" } else { Write-Output "YOK: $path" }
}
Write-Output "PostgreSQL, RabbitMQ, Java ve Docker bu betikle kurulmaz."
Write-Output "SQLite kabul edilmez."
Write-Output "Onay seçenekleri docs/PROVISION-WINDOWS.md içindedir. Onaysız seçenek çalıştırılmaz."
