# x-windows-defender: Microsoft Defender settings on a hosted Windows runner.
# Workloads:
#   npm_ci_ms:  npm ci of nestjs/nest (the r-nest-install upstream), warm npm cache
#   extract_ms: tar -xf of an archive with 20,000 small files
# Variants (interleaved: off, exclusion, disablert in each round):
#   off:        the runner default (its exclusions and its real-time setting)
#   exclusion:  Add-MpPreference -ExclusionPath for the workspace and the temp folders
#   disablert:  Set-MpPreference -DisableRealtimeMonitoring $true
# Each line: exp <id> <variant> <metric>=<value>
param(
  [int]$Rounds = 5,
  [string]$Out = "$env:RUNNER_TEMP\x1-results.txt"
)
$ErrorActionPreference = 'Stop'
$Exp = 'x-windows-defender'

function Emit($variant, $metric, $value) {
  $line = "exp $Exp $variant $metric=$value"
  Write-Output $line
  Add-Content -Path $Out -Value $line
}
function Note($text) {
  $line = "note $text"
  Write-Output $line
  Add-Content -Path $Out -Value $line
}

# Runner facts.
$cs = Get-CimInstance Win32_ComputerSystem
$os = Get-CimInstance Win32_OperatingSystem
Note "facts nproc=$($cs.NumberOfLogicalProcessors)"
Note "facts mem_total_mb=$([int]($cs.TotalPhysicalMemory / 1MB))"
Note "facts os=$($os.Version)"
$st = Get-MpComputerStatus
$pref = Get-MpPreference
Note "facts defender_realtime=$($st.RealTimeProtectionEnabled) amservice=$($st.AMServiceEnabled) antivirus=$($st.AntivirusEnabled)"
Note "facts defender_exclusions=$(($pref.ExclusionPath -join ';') -replace ' ','_')"
Note "facts defender_disable_realtime_pref=$($pref.DisableRealtimeMonitoring)"

$work = Join-Path $env:RUNNER_TEMP 'x1w'
New-Item -ItemType Directory -Force -Path $work | Out-Null
$tempDirs = @($env:GITHUB_WORKSPACE, $env:RUNNER_TEMP, $env:TEMP) | Where-Object { $_ } | Select-Object -Unique
$origExcl = @($pref.ExclusionPath | Where-Object { $_ })
# The runner default of the real-time setting. The off variant restores it.
$origDisableRt = [bool]$pref.DisableRealtimeMonitoring

# The npm project: nestjs/nest at the sha of the bench cell r-nest-install.
$src = Join-Path $env:GITHUB_WORKSPACE 'nest'
if (-not (Test-Path $src)) {
  git init -q $src
  git -C $src fetch -q --depth 1 https://github.com/nestjs/nest.git 1d4240ead2bfd5535ed7b16c62303db80cc0eeaa
  git -C $src checkout -q FETCH_HEAD
}
Push-Location $src
# Warm the npm cache once, so that the timed runs do not depend on the network.
npm ci --legacy-peer-deps --ignore-scripts --no-audit --no-fund --loglevel=error | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'npm ci (warm) failed' }
Pop-Location

# The archive: 20,000 files of 200 bytes in 200 folders.
$gen = Join-Path $work 'gen'
$tarFile = Join-Path $work 'small.tar'
python -c "import os,sys; r=sys.argv[1]; [os.makedirs(os.path.join(r,'d%03d'%d),exist_ok=True) or [open(os.path.join(r,'d%03d'%d,'f%03d.txt'%f),'w').write('x'*200) for f in range(100)] for d in range(200)]" $gen
tar -cf $tarFile -C $gen .
Remove-Item -Recurse -Force $gen

function Set-Variant($v) {
  switch ($v) {
    'off' {
      # The runner default: the original exclusions and the original real-time setting.
      foreach ($d in $tempDirs) { if ($origExcl -notcontains $d) { Remove-MpPreference -ExclusionPath $d -ErrorAction SilentlyContinue } }
      Set-MpPreference -DisableRealtimeMonitoring $origDisableRt -ErrorAction SilentlyContinue
    }
    'exclusion' {
      Set-MpPreference -DisableRealtimeMonitoring $origDisableRt -ErrorAction SilentlyContinue
      Add-MpPreference -ExclusionPath $tempDirs
    }
    'disablert' {
      foreach ($d in $tempDirs) { if ($origExcl -notcontains $d) { Remove-MpPreference -ExclusionPath $d -ErrorAction SilentlyContinue } }
      Set-MpPreference -DisableRealtimeMonitoring $true
    }
  }
  Start-Sleep -Seconds 2
}

# Check once that each command is allowed and has an effect.
$allowed = @{}
try {
  Add-MpPreference -ExclusionPath $tempDirs
  $now = (Get-MpPreference).ExclusionPath
  $allowed['exclusion'] = [bool]($now -contains $tempDirs[0])
  Note "allowed Add-MpPreference=$($allowed['exclusion']) exclusions_after=$(($now -join ';') -replace ' ','_')"
} catch { $allowed['exclusion'] = $false; Note "allowed Add-MpPreference=False error=$($_.Exception.Message -replace ' ','_')" }
try {
  Set-MpPreference -DisableRealtimeMonitoring $true
  Start-Sleep -Seconds 2
  $rt = (Get-MpComputerStatus).RealTimeProtectionEnabled
  $allowed['disablert'] = -not $rt
  Note "allowed Set-MpPreference_DisableRealtimeMonitoring=$($allowed['disablert']) realtime_after=$rt"
} catch { $allowed['disablert'] = $false; Note "allowed Set-MpPreference_DisableRealtimeMonitoring=False error=$($_.Exception.Message -replace ' ','_')" }
Set-Variant 'off'
Note "after_reset realtime=$((Get-MpComputerStatus).RealTimeProtectionEnabled)"

for ($r = 1; $r -le $Rounds; $r++) {
  foreach ($v in @('off', 'exclusion', 'disablert')) {
    if ($v -ne 'off' -and -not $allowed[$v]) { continue }
    Set-Variant $v
    Emit $v realtime ([int](Get-MpComputerStatus).RealTimeProtectionEnabled)

    Push-Location $src
    if (Test-Path node_modules) { cmd /c "rmdir /s /q node_modules" }
    $sw = [Diagnostics.Stopwatch]::StartNew()
    npm ci --legacy-peer-deps --ignore-scripts --no-audit --no-fund --prefer-offline --loglevel=error | Out-Null
    $sw.Stop()
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed ($v)" }
    Pop-Location
    Emit $v npm_ci_ms $sw.ElapsedMilliseconds

    $dest = Join-Path $work 'x'
    if (Test-Path $dest) { cmd /c "rmdir /s /q `"$dest`"" }
    New-Item -ItemType Directory -Path $dest | Out-Null
    $sw = [Diagnostics.Stopwatch]::StartNew()
    tar -xf $tarFile -C $dest
    $sw.Stop()
    if ($LASTEXITCODE -ne 0) { throw "tar failed ($v)" }
    Emit $v extract_ms $sw.ElapsedMilliseconds
  }
}
Set-Variant 'off'
