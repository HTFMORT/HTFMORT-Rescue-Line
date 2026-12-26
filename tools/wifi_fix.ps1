# Adds a WiFi network to the robot (or changes a network's password) and saves a report (wifi_report.txt).
# Works over the LAN cable, your home WiFi or the robot's own HTFMORT WiFi. Double-click add_wifi.bat.
param([string]$User = "pi")
$root = $PSScriptRoot
function Test-Robot([string]$h) {
  # the robot's own web page says HTFMORT; other devices with port 8080 (router, TV...) don't
  try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 "http://${h}:8080/"; return ($r.Content -match "HTFMORT") } catch { return $false }
}
function Find-Pi {
  # 1) cable straight to this laptop (Windows connection sharing, 192.168.137.x)
  if (Get-NetIPAddress -IPAddress 192.168.137.1 -ErrorAction SilentlyContinue) {
    $t = 1..254 | ForEach-Object { (New-Object Net.NetworkInformation.Ping).SendPingAsync("192.168.137.$_", 1000) }
    try { [Threading.Tasks.Task]::WaitAll($t) } catch {}
    $ok = @($t | ForEach-Object { try { $_.Result } catch {} } | Where-Object { $_ -and $_.Status -eq "Success" } |
            ForEach-Object { $_.Address.ToString() } | Where-Object { $_ -ne "192.168.137.1" })
    if ($ok.Count) { return $ok[0] }
  }
  # 2) every network this laptop is on: devices with port 8080 open, then check which one is the robot
  $mine = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {
    $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.IPAddress -notlike "192.168.56.*" })
  $myIps = @($mine | ForEach-Object { $_.IPAddress })
  $jobs = @()
  foreach ($a in $mine) {
    $p = $a.IPAddress.Split("."); $base = "$($p[0]).$($p[1]).$($p[2])"
    foreach ($i in 1..254) {
      $ip = "$base.$i"; if ($myIps -contains $ip) { continue }
      $c = New-Object Net.Sockets.TcpClient
      $jobs += [pscustomobject]@{ ip = $ip; c = $c; t = $c.ConnectAsync($ip, 8080) }
    }
  }
  try { [void][Threading.Tasks.Task]::WaitAll(@($jobs | ForEach-Object { $_.t }), 2500) } catch {}
  $open = @($jobs | Where-Object { $_.t.Status -eq "RanToCompletion" -and $_.c.Connected } | ForEach-Object { $_.ip } | Select-Object -Unique)
  $jobs | ForEach-Object { try { $_.c.Close() } catch {} }
  foreach ($h in $open + @("10.42.0.1", "raspberrypi.local")) {
    if (Test-Robot $h) { return $h }
    if ($open -contains $h) { "  $h has port 8080 but is not the robot (skipped)" | Out-Host }
  }
  return $null
}
"Looking for the Raspberry Pi ..."
$Ip = Find-Pi
if (-not $Ip) { "Raspberry Pi not found. Is the robot on? Is the LAN cable in the router (or in this laptop with sharing on)?"; exit 1 }
"Raspberry Pi: $Ip"
$o = "-o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
Set-Location $root
cmd /c "scp $o pi_wifi_fix.sh $User@${Ip}:~/"
if ($LASTEXITCODE -ne 0) { "Could not copy to the Pi."; exit 1 }
""
"If it asks for a password first, that's the Pi's password."
"Then type the WiFi name and password you want to add."
""
cmd /c "ssh -t $o $User@$Ip `"tr -d '\r' < ~/pi_wifi_fix.sh > ~/.wifi_fix.sh && bash ~/.wifi_fix.sh`""
cmd /c "scp $o $User@${Ip}:~/wifi_report.txt `"$root\wifi_report.txt`""
""
"Report saved as wifi_report.txt."
