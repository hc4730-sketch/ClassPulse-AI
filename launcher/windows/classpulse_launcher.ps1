# ClassPulse launcher for Windows: open / stop / status / shortcuts.
#
# NOT YET TESTED ON WINDOWS: written and reviewed on a Mac without PowerShell. Please report problems.
# Mirrors launcher/classpulse_launcher.sh (Mac): it only recognises a ClassPulse server of THIS project,
# never stops a program it did not start, and uses the next free port (8501-8510) if a port is taken.
#
#   ClassPulse.bat                -> open   (start if needed, then open the browser)
#   Stop ClassPulse.bat           -> stop   (only the service this launcher started)
#   Create Desktop Shortcuts.bat  -> shortcuts
# Logs: launcher\logs\launcher_windows.log and classpulse_server_windows*.log

param([ValidateSet("open", "stop", "status", "shortcuts")][string]$Action = "open")

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$App = Join-Path $Root "classpulse_app.py"
$Py = Join-Path $Root ".venv\Scripts\python.exe"
$Run = Join-Path $Root "launcher\run"
$Logs = Join-Path $Root "launcher\logs"
$StateFile = Join-Path $Run "classpulse_windows.json"
$ServerOut = Join-Path $Logs "classpulse_server_windows.log"
$ServerErr = Join-Path $Logs "classpulse_server_windows.err.log"
$LauncherLog = Join-Path $Logs "launcher_windows.log"
$Ports = 8501..8510
$WaitSeconds = 60

New-Item -ItemType Directory -Force -Path $Run, $Logs | Out-Null
Add-Type -AssemblyName System.Windows.Forms

function Log([string]$m) {
    Add-Content -Path $LauncherLog -Value ("{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m) -Encoding UTF8
}
function Show([string]$m, [string]$icon = "Information") {
    [System.Windows.Forms.MessageBox]::Show($m, "ClassPulse", "OK", $icon) | Out-Null
}
function Fail([string]$m) { Log "FAILED: $m"; Show $m "Error"; exit 1 }

function Get-ListenerPid([int]$port) {
    $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { return [int]$c.OwningProcess }
    return $null
}
function Get-Proc([int]$procId) {
    return Get-CimInstance Win32_Process -Filter "ProcessId=$procId" -ErrorAction SilentlyContinue
}
function Test-UnderRoot([string]$text) {
    return ($text -and $text.ToLower().Contains($Root.ToLower()))
}

# True if the process is a ClassPulse Streamlit server of THIS project. On Windows the venv's python.exe
# starts the real interpreter as a child, so the project path may only appear in a parent process.
function Test-ClassPulse($procId) {
    if (-not $procId) { return $false }
    $p = Get-Proc $procId
    if (-not $p) { return $false }
    $cmd = [string]$p.CommandLine
    if (-not ($cmd.ToLower().Contains("streamlit") -and $cmd.ToLower().Contains("classpulse_app.py"))) { return $false }
    $cur = $p
    for ($i = 0; $i -lt 4 -and $cur; $i++) {
        if ((Test-UnderRoot ([string]$cur.CommandLine)) -or (Test-UnderRoot ([string]$cur.ExecutablePath))) { return $true }
        $cur = Get-Proc ([int]$cur.ParentProcessId)
    }
    return $false
}

function Test-Healthy([int]$port) {
    try {
        $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri "http://localhost:$port/_stcore/health"
        return ($r.Content -match "ok")
    } catch { return $false }
}

# The service this launcher started, if still running: @{ start_pid; listener_pid; port }
function Get-Managed {
    if (-not (Test-Path $StateFile)) { return $null }
    $s = Get-Content $StateFile -Raw | ConvertFrom-Json
    $listener = Get-ListenerPid ([int]$s.port)
    if ($listener -and $listener -eq [int]$s.listener_pid -and (Test-ClassPulse $listener)) { return $s }
    Log "removing stale state file (port $($s.port), pid $($s.listener_pid) is no longer a ClassPulse service)"
    Remove-Item $StateFile -Force
    return $null
}

# Any ClassPulse server of this project on the known ports (also one started from a terminal).
function Find-AnyClassPulse {
    foreach ($port in $Ports) {
        $listener = Get-ListenerPid $port
        if ($listener -and (Test-ClassPulse $listener)) { return @{ listener_pid = $listener; port = $port } }
    }
    return $null
}

function Open-Browser([int]$port) { Log "opening http://localhost:$port"; Start-Process "http://localhost:$port" }

function Invoke-Open {
    $found = Get-Managed
    if (-not $found) { $found = Find-AnyClassPulse }
    if ($found -and (Test-Healthy ([int]$found.port))) {
        Log "already running (pid $($found.listener_pid), port $($found.port))"
        Open-Browser ([int]$found.port)
        return
    }
    if (-not (Test-Path $Py)) { Fail "The Python environment is missing ($Py). See TEAMMATES.md (Try the app). Log: $LauncherLog" }
    if (-not (Test-Path $App)) { Fail "classpulse_app.py was not found in $Root. Log: $LauncherLog" }

    $port = $null
    foreach ($p in $Ports) {
        $other = Get-ListenerPid $p
        if (-not $other) { $port = $p; break }
        Log "port $p is used by another program (pid $other); not touching it"
    }
    if (-not $port) { Fail "Ports 8501-8510 are all used by other programs. Close one and try again. Log: $LauncherLog" }

    Log "starting ClassPulse on port $port"
    $argList = @("-m", "streamlit", "run", "`"$App`"", "--server.port", "$port", "--server.headless", "true",
                 "--server.fileWatcherType", "none")
    $proc = Start-Process -FilePath $Py -ArgumentList $argList -WorkingDirectory $Root -WindowStyle Hidden `
        -RedirectStandardOutput $ServerOut -RedirectStandardError $ServerErr -PassThru

    for ($i = 0; $i -lt $WaitSeconds; $i++) {
        Start-Sleep -Seconds 1
        $listener = Get-ListenerPid $port
        if ($listener -and (Test-ClassPulse $listener) -and (Test-Healthy $port)) {
            @{ start_pid = $proc.Id; listener_pid = $listener; port = $port } | ConvertTo-Json | Set-Content $StateFile -Encoding UTF8
            Log "ready (start pid $($proc.Id), listener pid $listener, port $port)"
            Open-Browser $port
            return
        }
        if ($proc.HasExited -and -not $listener) { Fail "ClassPulse stopped while starting. Server logs: $ServerErr" }
    }
    Fail "ClassPulse did not become ready within $WaitSeconds seconds (it may still be starting). Server logs: $ServerErr"
}

function Invoke-Stop {
    $s = Get-Managed
    if ($s) {
        Log "stopping listener pid $($s.listener_pid) and start pid $($s.start_pid) (port $($s.port))"
        foreach ($procId in @([int]$s.listener_pid, [int]$s.start_pid)) {
            $p = Get-Proc $procId
            if ($p -and ([string]$p.CommandLine).ToLower().Contains("classpulse_app.py")) {
                Stop-Process -Id $procId -ErrorAction SilentlyContinue
            }
        }
        Start-Sleep -Seconds 2
        if (Get-ListenerPid ([int]$s.port)) { Fail "ClassPulse did not stop. Log: $LauncherLog" }
        Remove-Item $StateFile -Force
        Log "stopped"
        Show "ClassPulse stopped. All reflections, imports and review records are kept."
        return
    }
    $any = Find-AnyClassPulse
    if ($any) {
        Log "stop requested; ClassPulse on port $($any.port) was not started by the launcher; left running"
        Show "ClassPulse on port $($any.port) was started from a terminal, not by this launcher. Stop it there with Ctrl+C. Nothing was stopped."
        return
    }
    Show "ClassPulse is not running."
}

function Invoke-Status {
    $s = Get-Managed
    if ($s) { Write-Output "running (started by launcher): http://localhost:$($s.port)"; return }
    $any = Find-AnyClassPulse
    if ($any) { Write-Output "running (started from a terminal): http://localhost:$($any.port)"; return }
    Write-Output "not running"
}

function New-Shortcuts {
    $desktop = [Environment]::GetFolderPath("Desktop")
    $shell = New-Object -ComObject WScript.Shell
    foreach ($item in @(@("ClassPulse", "open"), @("Stop ClassPulse", "stop"))) {
        $lnk = $shell.CreateShortcut((Join-Path $desktop ($item[0] + ".lnk")))
        $lnk.TargetPath = "powershell.exe"
        $lnk.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$PSCommandPath`" " + $item[1]
        $lnk.WorkingDirectory = $Root
        $lnk.Save()
    }
    Show "Desktop shortcuts created: ClassPulse and Stop ClassPulse."
}

try {
    switch ($Action) {
        "open" { Invoke-Open }
        "stop" { Invoke-Stop }
        "status" { Invoke-Status }
        "shortcuts" { New-Shortcuts }
    }
} catch {
    Fail ("Unexpected error: " + $_.Exception.Message + " Log: " + $LauncherLog)
}
