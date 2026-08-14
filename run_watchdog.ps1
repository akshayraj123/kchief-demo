# AVATEC K-Chief AMS watchdog
# Runs every 5 min via Task Scheduler. If :8000 not LISTENING, start server.

$ErrorActionPreference = "SilentlyContinue"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher = Join-Path $root "run_server_background.bat"
$log = Join-Path $root "logs\watchdog.log"

if (-not (Test-Path (Split-Path $log))) { New-Item -ItemType Directory -Path (Split-Path $log) -Force | Out-Null }

$ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
function Log($m) { Add-Content -Path $log -Value "[$ts] $m" }

$port8000Listening = $false
try {
    $net = netstat -ano | Select-String ":8000" | Select-String "LISTENING"
    if ($net) { $port8000Listening = $true }
} catch {}

if ($port8000Listening) {
    Log "OK port 8000 LISTENING - no action"
    exit 0
}

Log "ALERT port 8000 NOT listening. Starting server via: $launcher"

# Kill any stale python processes with port :5020 stuck (orphan simulator)
Get-Process python -ErrorAction SilentlyContinue | ForEach-Object {
    $p = $_
    try {
        $conns = netstat -ano | Select-String "LISTENING" | Select-String "\s+$($p.Id)\s*$"
        if ($conns -and -not ($conns | Select-String ":8000")) {
            # Only python with ports but no 8000 = stale sim or crashed half-process
            Log "  Killing orphan python PID=$($p.Id) (ports but no 8000)"
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    } catch {}
}
Start-Sleep -Seconds 1

# TRUE detach using cmd START /MIN (not PS child, not job)
$cmdArgs = @('/c','start','"AMS-WDSTART"','/min','cmd','/c',"`"$launcher`"")
$proc = Start-Process -FilePath "cmd.exe" -ArgumentList $cmdArgs -WindowStyle Hidden -PassThru
Log "  START trigger cmd PID=$($proc.Id)"

Start-Sleep -Seconds 12

$net2 = netstat -ano | Select-String ":8000" | Select-String "LISTENING"
if ($net2) {
    Log "  RECOVERY SUCCESS — port 8000 now LISTENING"
    exit 0
} else {
    Log "  RECOVERY FAILED — port 8000 still dead after 12s"
    exit 1
}
