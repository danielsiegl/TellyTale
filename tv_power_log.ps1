<#
  Log on/off times of a Fire OS TV (e.g. Panasonic Fire TV) via ADB over the network.

  Setup on the TV (once):
    Settings > My Fire TV > About > click the device name 7x
    -> Developer Options > ADB debugging: ON
    First run: accept the "Allow USB debugging?" prompt on the TV, tick "Always allow".

  Requires: adb.exe (Android platform-tools) in PATH, or set $Adb below.
  Usage:    .\tv_power_log.ps1 -TvIp 192.168.1.50
  Output:   tv_power_log.csv  (Timestamp,State)
#>
param(
    [string]$TvIp     = "192.168.1.50",
    [int]   $Interval = 30,
    [string]$LogFile  = "$PSScriptRoot\tv_power_log.csv",
    [string]$Adb      = "adb"
)

$Target = "${TvIp}:5555"

function Invoke-Adb {
    param([string[]]$AdbArgs, [int]$TimeoutSec = 10)
    $job = Start-Job -ScriptBlock { param($exe, $a) & $exe @a 2>&1 } -ArgumentList $Adb, $AdbArgs
    if (Wait-Job $job -Timeout $TimeoutSec) {
        $out = Receive-Job $job
    } else {
        Stop-Job $job
        $out = ""
    }
    Remove-Job $job -Force
    return ($out -join "`n")
}

function Get-TvState {
    Invoke-Adb @("connect", $Target) 5 | Out-Null
    $out = Invoke-Adb @("-s", $Target, "shell", "dumpsys power")
    $line = $out -split "`n" | Where-Object { $_ -match "mWakefulness=" } | Select-Object -First 1
    if ($line -and $line -match "Awake") { return "ON" }
    # No answer: TV is in deep standby / network off -> treat as OFF
    return "OFF"
}

function Write-Log([string]$State) {
    $entry = [pscustomobject]@{
        Timestamp = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss")
        State     = $State
    }
    $entry | Export-Csv -Path $LogFile -Append -NoTypeInformation -Encoding UTF8
    Write-Host "$($entry.Timestamp)  $State"
}

$last = $null
while ($true) {
    $state = Get-TvState
    if ($state -ne $last) {
        Write-Log $state
        $last = $state
    }
    Start-Sleep -Seconds $Interval
}
