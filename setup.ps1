# ChronosMatch one-time setup. Safe to run again at any time.
# Run:  .\setup.ps1      (or double-click setup.bat)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root
. (Join-Path $root 'scripts\common.ps1')

Step 'Checking Python 3.10 or newer'
$python = Find-Python
if (-not $python) {
    Stop-WithHelp "Python 3.10+ was not found.`nInstall it from https://www.python.org/downloads/ and tick 'Add python.exe to PATH' in the installer, then reopen this window and run setup again.`nIf Windows opens the Microsoft Store when you type 'python', turn off 'App execution aliases' for python in Windows Settings."
}
Ok "Python $($python.Version)"

Step 'Checking Node.js (needed only for the website)'
$node = Find-Node
if (-not $node) {
    Stop-WithHelp "Node.js was not found.`nInstall the LTS version from https://nodejs.org/en/download, then close and reopen VS Code (so PATH refreshes) and run setup again."
}
if (-not $node.Supported) {
    Stop-WithHelp "Node.js $($node.Version) is too old for Vite 7. Install Node 22.12 or newer from https://nodejs.org/en/download and run setup again."
}
Ok "Node $($node.Version)"
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    Stop-WithHelp "npm.cmd was not found next to Node. Reinstall Node.js from https://nodejs.org/en/download."
}

Step 'Checking MongoDB'
$uri = Get-EnvValue $root 'CHRONOSMATCH_MONGODB_URI' 'mongodb://127.0.0.1:27017'
if (Test-Port '127.0.0.1' 27017) {
    Ok 'MongoDB is already running on 127.0.0.1:27017'
} elseif (Find-Mongod) {
    Ok "mongod found at $(Find-Mongod). start.ps1 will launch it for you."
} elseif ($uri -notmatch '127\.0\.0\.1|localhost') {
    Ok "Using the MongoDB configured in .env"
} else {
    Fail "MongoDB Community Server was not found. Install it from https://www.mongodb.com/try/download/community (choose 'Install MongoDB as a Service'), then run start.ps1."
    $missingMongo = $true
}

Step 'Creating the Python environment (.venv)'
$venvPython = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $venvPython)) {
    $prefix = $python.Prefix
    & $python.Exe @prefix -m venv (Join-Path $root '.venv')
    if ($LASTEXITCODE -ne 0) { Stop-WithHelp 'Could not create .venv. Delete the .venv folder if it exists and run setup again.' }
}
Ok '.venv ready'

Step 'Installing Python packages (this can take a minute)'
& $venvPython -m pip install --disable-pip-version-check --upgrade pip | Out-Null
& $venvPython -m pip install --disable-pip-version-check -r (Join-Path $root 'requirements-dev.txt')
if ($LASTEXITCODE -ne 0) { Stop-WithHelp 'pip could not install the packages. Check your internet connection and run setup again.' }
Ok 'Python packages installed'

Step 'Creating the .env settings file'
if (-not (Test-Path (Join-Path $root '.env'))) {
    Copy-Item (Join-Path $root '.env.example') (Join-Path $root '.env')
    Ok '.env created from .env.example'
} else {
    Ok '.env already exists (left unchanged)'
}

Step 'Installing website packages (npm install)'
Push-Location (Join-Path $root 'frontend')
try {
    & npm.cmd install --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { Stop-WithHelp 'npm install failed. Check your internet connection, delete frontend\node_modules and run setup again.' }
} finally { Pop-Location }
Ok 'Website packages installed'

Write-Host ""
if ($missingMongo) {
    Write-Host 'Setup finished, but MongoDB still needs to be installed (see above).' -ForegroundColor Yellow
} else {
    Write-Host 'Setup finished. Next:  .\start.ps1' -ForegroundColor Green
}
