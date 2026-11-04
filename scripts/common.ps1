# Shared helpers for setup.ps1 and start.ps1. ASCII only so Windows PowerShell 5.1 reads it correctly.

function Step($message) { Write-Host ""; Write-Host "==> $message" -ForegroundColor Cyan }
function Ok($message)   { Write-Host "    OK   $message" -ForegroundColor Green }
function Warn($message) { Write-Host "    NOTE $message" -ForegroundColor Yellow }
function Fail($message) { Write-Host "    FIX  $message" -ForegroundColor Red }

function Stop-WithHelp($message) {
    Write-Host ""
    Write-Host $message -ForegroundColor Red
    Write-Host ""
    exit 1
}

# Returns @{ Exe = ...; Prefix = @(...); Version = '3.12' } or $null.
function Find-Python {
    $candidates = @(
        @{ Exe = 'py';      Prefix = @('-3') },
        @{ Exe = 'python';  Prefix = @() },
        @{ Exe = 'python3'; Prefix = @() }
    )
    foreach ($candidate in $candidates) {
        if (-not (Get-Command $candidate.Exe -ErrorAction SilentlyContinue)) { continue }
        try {
            $prefix = $candidate.Prefix
            $text = & $candidate.Exe @prefix -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($LASTEXITCODE -eq 0 -and $text -match '^\d+\.\d+$' -and [version]$text -ge [version]'3.10') {
                return @{ Exe = $candidate.Exe; Prefix = $candidate.Prefix; Version = $text }
            }
        } catch { }
    }
    return $null
}

# Finds node.exe even when it is installed but missing from PATH, and fixes PATH for this window.
function Find-Node {
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        $folders = @('C:\')
        if ($env:ProgramFiles)        { $folders += (Join-Path $env:ProgramFiles 'nodejs') }
        if (${env:ProgramFiles(x86)}) { $folders += (Join-Path ${env:ProgramFiles(x86)} 'nodejs') }
        if ($env:LOCALAPPDATA)        { $folders += (Join-Path $env:LOCALAPPDATA 'Programs\nodejs') }
        foreach ($folder in $folders) {
            if ($folder -and (Test-Path (Join-Path $folder 'node.exe'))) {
                $env:Path = "$folder;$env:Path"
                break
            }
        }
    }
    $node = Get-Command node -ErrorAction SilentlyContinue
    if (-not $node) { return $null }
    $raw = (& node -v 2>$null)
    if ($raw -notmatch '^v(\d+)\.(\d+)') { return $null }
    $major = [int]$Matches[1]; $minor = [int]$Matches[2]
    $supported = ($major -ge 23) -or ($major -eq 22 -and $minor -ge 12) -or ($major -eq 20 -and $minor -ge 19)
    return @{ Version = $raw.Trim(); Supported = $supported }
}

function Find-Mongod {
    $command = Get-Command mongod -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}) | Where-Object { $_ }
    foreach ($root in $roots) {
        $found = Get-ChildItem -Path (Join-Path $root 'MongoDB\Server') -Filter mongod.exe -Recurse -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1
        if ($found) { return $found.FullName }
    }
    return $null
}

function Test-Port($hostName, $port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $pending = $client.BeginConnect($hostName, $port, $null, $null)
        if (-not $pending.AsyncWaitHandle.WaitOne(800)) { return $false }
        $client.EndConnect($pending)
        return $true
    } catch { return $false } finally { $client.Close() }
}

# Reads KEY=value from .env (falls back to the default). Ignores comments.
function Get-EnvValue($root, $key, $default) {
    $file = Join-Path $root '.env'
    if (Test-Path $file) {
        foreach ($line in Get-Content $file) {
            if ($line -match "^\s*$key\s*=\s*(.*?)\s*$") { return $Matches[1].Trim('"').Trim("'") }
        }
    }
    return $default
}

function Wait-For($seconds, [scriptblock]$check) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try { if (& $check) { return $true } } catch { }
        Start-Sleep -Milliseconds 700
    }
    return $false
}
