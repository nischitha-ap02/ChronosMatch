# Starts MongoDB (if needed), the API and the website, then opens the browser.
# Run:  .\start.ps1            (or double-click start.bat)
#       .\start.ps1 -CreateAdmin   also creates the administrator account (first time only)
param([switch]$CreateAdmin)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root
. (Join-Path $root 'scripts\common.ps1')

$venvPython = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython) -or -not (Test-Path (Join-Path $root 'frontend\node_modules')) -or -not (Test-Path (Join-Path $root '.env'))) {
    Step 'First run: running setup'
    & (Join-Path $root 'setup.ps1')
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPython)) { Stop-WithHelp 'Setup did not finish. Fix the problem shown above and run start.ps1 again.' }
}
$node = Find-Node
if (-not $node) { Stop-WithHelp 'Node.js was not found. Install it from https://nodejs.org/en/download and reopen VS Code.' }

$apiPort = [int](Get-EnvValue $root 'CHRONOSMATCH_PORT' '8000')
$webPort = 5173
$uri = Get-EnvValue $root 'CHRONOSMATCH_MONGODB_URI' 'mongodb://127.0.0.1:27017'
$mongoHost = '127.0.0.1'; $mongoPort = 27017
if ($uri -match '^mongodb://(?:[^@/]*@)?([^:/,]+)(?::(\d+))?') {
    $mongoHost = $Matches[1]
    if ($Matches[2]) { $mongoPort = [int]$Matches[2] }
}

Step 'MongoDB'
if (Test-Port $mongoHost $mongoPort) {
    Ok "MongoDB is running on ${mongoHost}:${mongoPort}"
} elseif ($mongoHost -notin @('127.0.0.1', 'localhost')) {
    Stop-WithHelp "MongoDB at ${mongoHost}:${mongoPort} is not reachable. Check CHRONOSMATCH_MONGODB_URI in .env and your network."
} else {
    try { Start-Service -Name MongoDB -ErrorAction Stop; Warn 'Started the MongoDB Windows service' } catch { }
    if (-not (Wait-For 8 { Test-Port '127.0.0.1' $mongoPort })) {
        $mongod = Find-Mongod
        if (-not $mongod) {
            Stop-WithHelp "MongoDB is not running and mongod.exe was not found.`nInstall MongoDB Community Server from https://www.mongodb.com/try/download/community, then run start.ps1 again."
        }
        $dataDir = Join-Path $root 'data\mongodb'
        New-Item -ItemType Directory -Force $dataDir | Out-Null
        Warn "Starting mongod in its own window (data folder: $dataDir). Close that window to stop MongoDB."
        Start-Process -FilePath $mongod -ArgumentList @('--dbpath', "`"$dataDir`"", '--bind_ip', '127.0.0.1', '--port', "$mongoPort") -WindowStyle Minimized | Out-Null
        if (-not (Wait-For 25 { Test-Port '127.0.0.1' $mongoPort })) {
            Stop-WithHelp "MongoDB did not start. Look at the minimized mongod window for the error. A common cause is another mongod already using the data folder or port $mongoPort."
        }
    }
    Ok 'MongoDB is running'
}

if ($CreateAdmin) {
    Step 'Creating the administrator account'
    & $venvPython -m app.provision_admin
}

Step 'API (FastAPI)'
if (Test-Port '127.0.0.1' $apiPort) {
    $healthy = $false
    try { $healthy = (Invoke-RestMethod "http://127.0.0.1:$apiPort/api/health" -TimeoutSec 3).connected } catch { }
    if ($healthy) { Ok "API already running on port $apiPort" }
    else { Stop-WithHelp "Port $apiPort is used by another program.`nFind it with:  netstat -ano | findstr :$apiPort`nthen close it, or change CHRONOSMATCH_PORT in .env." }
} else {
    $apiCommand = "Set-Location '$root'; & '$venvPython' -m uvicorn app.web:app --host 127.0.0.1 --port $apiPort"
    Start-Process powershell -ArgumentList @('-NoExit', '-NoProfile', '-Command', $apiCommand) | Out-Null
    $up = Wait-For 40 { (Invoke-RestMethod "http://127.0.0.1:$apiPort/api/health" -TimeoutSec 2).connected }
    if (-not $up) { Stop-WithHelp "The API did not become healthy. Read the error in the new API window (usually MongoDB is not reachable, or a package is missing: run setup.ps1)." }
    Ok "API running on http://127.0.0.1:$apiPort"
}

Step 'Website (Vite)'
if (Test-Port '127.0.0.1' $webPort) {
    Ok "Something is already listening on port $webPort (assuming it is the ChronosMatch website)"
} else {
    $webCommand = "Set-Location '$(Join-Path $root 'frontend')'; npm.cmd run dev"
    Start-Process powershell -ArgumentList @('-NoExit', '-NoProfile', '-Command', $webCommand) | Out-Null
    if (-not (Wait-For 40 { Test-Port '127.0.0.1' $webPort })) {
        Stop-WithHelp "The website did not start. Read the error in the new website window. If it says the port is in use, close the old one: netstat -ano | findstr :$webPort"
    }
    Ok "Website running on http://127.0.0.1:$webPort"
}

Write-Host ""
Write-Host "ChronosMatch is ready:  http://127.0.0.1:$webPort" -ForegroundColor Green
Write-Host "Admin sign-in:          http://127.0.0.1:$webPort/admin/login   (create it once with: .\start.ps1 -CreateAdmin)"
Write-Host "To stop: close the API and website windows (Ctrl+C), and the mongod window if this script opened one."
Start-Process "http://127.0.0.1:$webPort" | Out-Null
