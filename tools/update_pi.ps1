# Copies the new Pi files to the robot and sets it up (server at boot + own WiFi HTFMORT).
# Double-click update_pi.bat. The first time it asks for the Pi's password (then never again: it installs an ssh key).
param([string]$Ip, [string]$User = "pi", [switch]$Speaker)      # -Speaker: also install the driver of the I2S amplifier (speaker_setup.bat)
$root = Split-Path $PSScriptRoot -Parent    # the repository folder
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
if (-not $Ip) { "Looking for the Raspberry Pi ..."; $Ip = Find-Pi }
if (-not $Ip) { "Raspberry Pi not found (cable plugged in? robot on? sharing on?)"; exit 1 }
"Raspberry Pi: $Ip"
$o = "-o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 -o ServerAliveInterval=5 -o ServerAliveCountMax=3"
$dir = "htfmort/pi"      # on the Pi, in the home folder
$key = Join-Path $env:USERPROFILE ".ssh\id_ed25519"
New-Item -ItemType Directory -Force (Split-Path $key) | Out-Null
if (-not (Test-Path $key)) { cmd /c "ssh-keygen -t ed25519 -N `"`" -f `"$key`" -q" }
cmd /c "ssh $o -o BatchMode=yes $User@$Ip true 2>nul"
if ($LASTEXITCODE -ne 0) {
  ""
  "Type the Pi's password (nothing shows while you type), then Enter. Only this once:"
  cmd /c "type `"$key.pub`" | ssh $o $User@$Ip `"mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys`""
  if ($LASTEXITCODE -ne 0) { "Could not log in."; exit 1 }
}
""
# Only what is different goes over the WiFi, packed in one file. The Pi unpacks it when it has arrived whole,
# so a broken connection never leaves a mix of old and new files. The robot's config.json, music and logs are never touched.
function Try-Again([string]$what, [string]$line) {
  foreach ($n in 1..4) {
    cmd /c $line
    $script:ok = $LASTEXITCODE -eq 0
    if ($script:ok) { return }
    if ($n -lt 4) { "  $what broke off, trying again ($($n + 1) of 4) ..."; Start-Sleep 3 }
  }
}
"Comparing the files ..."
Set-Location (Join-Path $root "pi")
$here = @("line.py collect.py linevision.py record.py simfield.py server.py vision.py camera.py audio.py beats.py shows.py dance.py see.py install_camera.sh config.example.json".Split(" "))
$here += @(Get-ChildItem static, models -Recurse -File | ForEach-Object { (Resolve-Path -Relative $_.FullName).Substring(2).Replace("\", "/") })
$there = @{}; $wifi = 0; $got = $false
foreach ($n in 1..4) {
  $list = @(cmd /c "ssh $o $User@$Ip `"mkdir -p ~/$dir && cd ~/$dir && (find . -maxdepth 1 -type f \( -name '*.py' -o -name 'install_camera.sh' -o -name 'config.example.json' \) -exec md5sum {} + ; find static models -type f -exec md5sum {} + 2>/dev/null; grep wlan0 /proc/net/wireless; echo LIST_END)`"")
  if ($list -contains "LIST_END") { $got = $true; break }
  if ($n -lt 4) { "  the connection broke off, trying again ($($n + 1) of 4) ..."; Start-Sleep 3 }
}
if (-not $got) { "The Pi does not answer. Nothing was changed. Put the robot closer to the router and start again."; exit 1 }
foreach ($l in $list) {
  if ($l -match "^([0-9a-f]{32}) [ *](?:\./)?(.+)$") { $there[$matches[2]] = $matches[1] }
  elseif ($l -match "wlan0:\s+\S+\s+\S+\s+(-\d+)") { $wifi = [int]$matches[1] }
}
if ($wifi -lt -75 -and $Ip -notlike "192.168.137.*") { "  The robot's WiFi is weak ($wifi dBm, good is -65 or better): put it closer to the router." }
$new = @($here | Where-Object { $there[$_] -ne (Get-FileHash -Algorithm MD5 -LiteralPath $_).Hash.ToLower() })
if (-not $new.Count) { "Nothing new to copy, the Pi has all $($here.Count) files already." }
else {
  $pack = Join-Path $env:TEMP "htf_update.tgz"; $names = Join-Path $env:TEMP "htf_update.txt"
  [IO.File]::WriteAllText($names, ($new -join "`n") + "`n")
  cmd /c "%SystemRoot%\System32\tar.exe -czf `"$pack`" -T `"$names`""
  if ($LASTEXITCODE -ne 0) { "Could not pack the files."; exit 1 }
  $sum = (Get-FileHash -Algorithm MD5 -LiteralPath $pack).Hash.ToLower()
  "Copying $($new.Count) of $($here.Count) files, $([math]::Ceiling((Get-Item $pack).Length / 1kb)) kB: $(($new | Select-Object -First 12) -join ', ')$(if ($new.Count -gt 12) { ' ...' })"
  Try-Again "The copy" "scp $o `"$pack`" $User@${Ip}:.htf_update.tgz"
  if (-not $ok) { "Copy failed, the Pi still has its old files. Put the robot closer to the router and start again."; exit 1 }
  Try-Again "The unpacking" "ssh $o $User@$Ip `"cd ~ && echo '$sum  .htf_update.tgz' | md5sum -c --quiet && tar -xzmf .htf_update.tgz -C ~/$dir`""
  if (-not $ok) { "Unpacking failed, start update_pi again."; exit 1 }
}
Try-Again "The copy" "scp $o ..\tools\pi_setup.sh ..\tools\pi_status.sh $User@${Ip}:"
if (-not $ok) { "Copy failed."; exit 1 }
""
"Setting up the Pi (if it asks for a password, it's the Pi's password) ..."
foreach ($n in 1..4) {
  cmd /c "ssh -t $o $User@$Ip `"tr -d '\r' < ~/pi_setup.sh > ~/.pi_setup_lf.sh && bash ~/.pi_setup_lf.sh`""
  if ($LASTEXITCODE -ne 255) { break }              # 255 = the connection broke, the setup itself can run again
  if ($n -lt 4) { "  the connection broke off, trying again ($($n + 1) of 4) ..."; Start-Sleep 3 } else { "The Pi does not answer any more. Start update_pi again."; exit 1 }
}
""
if ($Speaker) {
  "Installing the speaker driver ..."
  Set-Location (Join-Path $root "pi")
  cmd /c "scp $o ..\tools\speaker_setup.sh $User@${Ip}:~/"
  if ($LASTEXITCODE -ne 0) { "Copy failed."; exit 1 }
  cmd /c "ssh -t $o $User@$Ip `"tr -d '\r' < ~/speaker_setup.sh > ~/.speaker_setup_lf.sh && bash ~/.speaker_setup_lf.sh`""
  ""
  "Done. When the Pi is back, open the page: Music > Test the speaker."
  exit 0
}
"Checking the Pi ..."
Set-Location $PSScriptRoot
cmd /c "ssh $o $User@$Ip `"tr -d '\r' < ~/pi_status.sh | bash`" > pi_status.txt 2>&1"
Get-Content pi_status.txt | Select-Object -First 12
""
"Done. Web page: http://${Ip}:8080   (full report: pi_status.txt)"
