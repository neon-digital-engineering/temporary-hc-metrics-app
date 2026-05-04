param(
    [switch]$SyncDeps,
    [int]$ApiPort = 8011,
    [int]$WebPort = 5173,
    [switch]$StopExisting,
    [switch]$VisibleWindows
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$apiDir = Join-Path $repoRoot "api"
$webDir = Join-Path $repoRoot "web"
$venvPython = Join-Path $apiDir ".venv\Scripts\python.exe"

function Confirm-CommandExists {
    param([string]$Name)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Required command '$Name' not found in PATH."
    }
}

function Get-ListeningPidsForPort {
    param([int]$Port)
    $pids = @()
    if (Get-Command Get-NetTCPConnection -ErrorAction SilentlyContinue) {
        try { $pids = Get-NetTCPConnection -LocalPort $Port -ErrorAction Stop | Select-Object -ExpandProperty OwningProcess -Unique }
        catch { $pids = @() }
    }
    if (-not $pids) {
        $lines = netstat -ano -p tcp | Select-String -Pattern "^\s*TCP\s+\S+:$Port\s+\S+\s+\S+\s+\d+\s*$"
        foreach ($line in $lines) {
            $parts = ($line -split "\s+") | Where-Object { $_ -ne "" }
            if ($parts.Count -gt 0) { $pids += $parts[-1] }
        }
    }
    return $pids | Where-Object { $_ -and $_.ToString() -match "^\d+$" } | ForEach-Object { [int]$_ } | Where-Object { $_ -gt 0 } | Select-Object -Unique
}

function Confirm-PortAvailable {
    param([int]$Port, [string]$ServiceName)
    $listeningPids = Get-ListeningPidsForPort -Port $Port
    if (-not $listeningPids) { Write-Host "$ServiceName port $Port is available."; return }
    if (-not $StopExisting) {
        throw "$ServiceName port $Port is in use by PID(s): $($listeningPids -join ', '). Rerun with -StopExisting to stop them."
    }
    foreach ($procId in $listeningPids) {
        Stop-Process -Id $procId -Force -ErrorAction Stop
        Write-Host "Stopped PID $procId on port $Port."
    }
}

function Wait-ForHttp {
    param([string]$Url, [int]$TimeoutSeconds = 45)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        try {
            $resp = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec 2
            if ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 500) { return $true }
        } catch {}
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    return $false
}

function Start-ServiceProcess {
    param([string]$Command)
    $procArgs = @("-NoProfile", "-NoExit", "-Command", $Command)
    if ($VisibleWindows) { return Start-Process powershell -ArgumentList $procArgs -PassThru }
    return Start-Process powershell -ArgumentList $procArgs -WindowStyle Hidden -PassThru
}

Write-Host "Checking prerequisites..."
Confirm-CommandExists "python"
Confirm-CommandExists "node"
Confirm-CommandExists "npm"

if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "Creating API virtual environment..."
    Push-Location $apiDir
    try {
        python -m venv .venv
        & $venvPython -m pip install -r requirements.txt
    } finally {
        Pop-Location
    }
} elseif ($SyncDeps) {
    Write-Host "Syncing API dependencies..."
    Push-Location $apiDir
    try { & $venvPython -m pip install -r requirements.txt }
    finally { Pop-Location }
}

if ($SyncDeps -or -not (Test-Path -LiteralPath (Join-Path $webDir "node_modules"))) {
    Write-Host "Installing web dependencies..."
    Push-Location $webDir
    try {
        if (Test-Path -LiteralPath (Join-Path $webDir "package-lock.json")) { npm ci }
        else { npm install }
    } finally {
        Pop-Location
    }
}

Confirm-PortAvailable -Port $ApiPort -ServiceName "API"
Confirm-PortAvailable -Port $WebPort -ServiceName "UI"

$apiUrl = "http://localhost:$ApiPort"
$webUrl = "http://localhost:$WebPort"

$apiCmd = "Set-Location '$apiDir'; & '$venvPython' -m uvicorn main:app --host localhost --port $ApiPort --reload"
$webCmd = "`$env:VITE_API_BASE_URL='$apiUrl'; Set-Location '$webDir'; npm run dev -- --host localhost --port $WebPort --strictPort"

Write-Host "Starting API..."
$apiProc = Start-ServiceProcess -Command $apiCmd
Write-Host "API PID: $($apiProc.Id)"

Write-Host "Starting Web..."
$webProc = Start-ServiceProcess -Command $webCmd
Write-Host "Web PID: $($webProc.Id)"

Write-Host "Waiting for services to become healthy..."
$apiHealthy = Wait-ForHttp -Url "$apiUrl/health" -TimeoutSeconds 45
$webHealthy = Wait-ForHttp -Url $webUrl -TimeoutSeconds 45

if (-not $apiHealthy -or -not $webHealthy) {
    Write-Host ""
    Write-Host "Startup health checks failed."
    Write-Host "  API healthy: $apiHealthy"
    Write-Host "  UI healthy:  $webHealthy"
    Write-Host "Inspect opened server windows for errors."
    foreach ($p in @($apiProc, $webProc)) {
        if ($p -and -not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue }
    }
    throw "Greenhouse Metrics App failed to start."
}

Write-Host ""
Write-Host "Greenhouse Metrics App is running:"
Write-Host "  API: $apiUrl/docs"
Write-Host "  Web: $webUrl"
Write-Host ""
Write-Host "Use -SyncDeps to refresh pinned dependencies."
Write-Host "Use -StopExisting to kill processes on conflicting ports."
Write-Host "Use -VisibleWindows to show the backend/frontend server windows."
