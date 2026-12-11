param(
    [switch]$Build,
    [switch]$Launch,
    [string]$DeviceSerial = ''
)

$ErrorActionPreference = 'Stop'
$androidProject = Split-Path -Parent $PSScriptRoot
$apkPath = Join-Path $androidProject 'app\build\outputs\apk\debug\app-debug.apk'

if ($Build) {
    $previousJava = $env:JAVA_HOME
    try {
        $javaCandidates = @($env:JAVA_HOME)
        $jdksFolder = Join-Path $env:USERPROFILE '.jdks'
        if (Test-Path -LiteralPath $jdksFolder) {
            $javaCandidates += @(Get-ChildItem -LiteralPath $jdksFolder -Directory | ForEach-Object { $_.FullName })
        }
        $java21 = $javaCandidates | Where-Object {
            $_ -and (Test-Path -LiteralPath (Join-Path $_ 'release')) -and
            ((Get-Content -LiteralPath (Join-Path $_ 'release')) -match '^JAVA_VERSION="21[\."]')
        } | Select-Object -First 1
        if (-not $java21) {
            throw 'JDK 21 introuvable. Configure JAVA_HOME avec le JDK 21 choisi dans Android Studio, puis relance avec -Build.'
        }
        $env:JAVA_HOME = $java21
        Push-Location $androidProject
        try {
            & (Join-Path $androidProject 'gradlew.bat') ':app:assembleDebug' '--offline' '--console=plain'
            if ($LASTEXITCODE -ne 0) { throw 'Compilation impossible. Consulte les messages Gradle ci-dessus.' }
        } finally { Pop-Location }
    } finally { $env:JAVA_HOME = $previousJava }
}

if (-not (Test-Path -LiteralPath $apkPath)) {
    throw 'APK absent. Compile depuis Android Studio ou relance ce script avec -Build.'
}

$sdkCandidates = @($env:ANDROID_SDK_ROOT, $env:ANDROID_HOME)
$propertiesPath = Join-Path $androidProject 'local.properties'
if (Test-Path -LiteralPath $propertiesPath) {
    $sdkLine = Get-Content -LiteralPath $propertiesPath | Where-Object { $_ -match '^sdk\.dir=' } | Select-Object -First 1
    if ($sdkLine) {
        $sdkCandidates += $sdkLine.Substring(8).Replace('\\', '\').Replace('\:', ':')
    }
}
if ($env:LOCALAPPDATA) { $sdkCandidates += Join-Path $env:LOCALAPPDATA 'Android\Sdk' }
$adbPath = $sdkCandidates | Where-Object { $_ } | ForEach-Object { Join-Path $_ 'platform-tools\adb.exe' } |
    Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $adbPath) {
    $command = Get-Command 'adb.exe' -ErrorAction SilentlyContinue
    if ($command) { $adbPath = $command.Source }
}
if (-not $adbPath) { throw 'ADB introuvable. Installe Android SDK Platform-Tools dans Android Studio.' }

$deviceLines = @(& $adbPath 'devices')
if ($LASTEXITCODE -ne 0) { throw 'ADB ne répond pas. Vérifie Android SDK Platform-Tools.' }
$devices = @($deviceLines | ForEach-Object { if ($_ -match '^([\w.:-]+)\s+device\s*$') { $Matches[1] } })
if ($DeviceSerial) {
    if ($DeviceSerial -notin $devices) { throw 'Le téléphone demandé ne figure pas parmi les appareils connectés et autorisés.' }
} elseif ($devices.Count -eq 1) {
    $DeviceSerial = $devices[0]
} elseif ($devices.Count -eq 0) {
    throw 'Aucun téléphone autorisé. Branche le Razr, déverrouille-le et accepte le débogage USB.'
} else {
    throw 'Plusieurs appareils sont connectés. Utilise -DeviceSerial avec le numéro indiqué par adb devices.'
}

Write-Host 'Installation de Caméra Photobooth…'
$previousErrorPreference = $ErrorActionPreference
try {
    $ErrorActionPreference = 'Continue'
    $installationOutput = @(& $adbPath '-s' $DeviceSerial 'install' '-r' $apkPath 2>&1)
    $installationExitCode = $LASTEXITCODE
} finally { $ErrorActionPreference = $previousErrorPreference }
$installationDetails = ($installationOutput | ForEach-Object { $_.ToString() }) -join "`n"
Write-Host $installationDetails
if ($installationExitCode -ne 0) {
    if ($installationDetails -match 'INSTALL_FAILED_UPDATE_INCOMPATIBLE') {
        throw "Signature APK différente de l'application installée. Recompile avec la clé debug d'origine ; ne désinstalle pas l'application pour conserver ses données.`n$installationDetails"
    }
    throw "Installation refusée par ADB :`n$installationDetails"
}
if ($Launch) {
    & $adbPath '-s' $DeviceSerial 'shell' 'am' 'start' '-n' 'com.cyril.photobooth.cameraprobe/.MainActivity'
    if ($LASTEXITCODE -ne 0) { throw "L'APK est installé, mais son ouverture a échoué. Ouvre Caméra Photobooth sur le Razr." }
}
Write-Host "Installation terminée. Les données existantes de l'application sont conservées."
