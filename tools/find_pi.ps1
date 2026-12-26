# Finds the robot's web page: looks for port 8080 on every network this laptop is on
# (WiFi / phone hotspot, Ethernet cable, the robot's own HTFMORT network).
$out = Join-Path $PSScriptRoot "found_pi.txt"
"Looking for the robot's server (port 8080) on all networks ..."
$mine = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object {
  $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.IPAddress -notlike "192.168.56.*" })
$jobs = @()
foreach ($a in $mine) {
  $p = $a.IPAddress.Split(".")
  $base = "$($p[0]).$($p[1]).$($p[2])"
  foreach ($i in 1..254) {
    $ip = "$base.$i"
    if ($ip -eq $a.IPAddress) { continue }
    $c = New-Object Net.Sockets.TcpClient
    $jobs += [pscustomobject]@{ ip = $ip; c = $c; t = $c.ConnectAsync($ip, 8080); via = $a.InterfaceAlias }
  }
}
try { [void][Threading.Tasks.Task]::WaitAll(@($jobs | ForEach-Object { $_.t }), 2500) } catch {}
$found = @($jobs | Where-Object { $_.t.Status -eq "RanToCompletion" -and $_.c.Connected })
$jobs | ForEach-Object { try { $_.c.Close() } catch {} }
$lines = @("time: " + (Get-Date), "my addresses: " + (($mine | ForEach-Object { "$($_.IPAddress) ($($_.InterfaceAlias))" }) -join ", "))
if ($found.Count) {
  foreach ($f in $found) { $lines += "SERVER: http://$($f.ip):8080   (via $($f.via))" }
} else {
  $lines += "no server found: is the robot on and on the same network as this laptop?"
}
$lines | Out-File -Encoding utf8 $out
$lines
