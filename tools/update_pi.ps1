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
$o = "-o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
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
"Copying the files ..."
cmd /c "ssh $o $User@$Ip mkdir -p htfmort/pi"
Set-Location (Join-Path $root "pi")
cmd /c "scp $o line.py linevision.py record.py simfield.py server.py vision.py camera.py collect.py audio.py beats.py shows.py dance.py see.py install_camera.sh config.example.json $User@${Ip}:~/htfmort/pi/"
if ($LASTEXITCODE -ne 0) { "Copy failed."; exit 1 }
cmd /c "scp $o -r static models $User@${Ip}:~/htfmort/pi/"
if ($LASTEXITCODE -ne 0) { "Copy failed."; exit 1 }
cmd /c "scp $o ..\tools\pi_setup.sh ..\tools\pi_status.sh $User@${Ip}:~/"
""
"Setting up the Pi (if it asks for a password, it's the Pi's password) ..."
cmd /c "ssh -t $o $User@$Ip `"tr -d '\r' < ~/pi_setup.sh > ~/.pi_setup_lf.sh && bash ~/.pi_setup_lf.sh`""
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
