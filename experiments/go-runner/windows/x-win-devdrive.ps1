# x-win-devdrive: a Dev Drive (ReFS) in a VHDX for the work folders on windows-2025.
# Workloads (each variant has its own copy of the sources and the caches):
#   npm_ci_ms:    npm ci of nestjs/nest (the r-nest-install pin), warm npm cache
#   extract_ms:   tar -xf of an archive with 20,000 small files
#   go_build_ms:  go build ./cmd/gh of cli/cli v2.106.1, empty GOCACHE, warm GOMODCACHE
# Variants (interleaved: off, devdrive in each round):
#   off:      the sources on D:, the caches at the runner default locations
#   devdrive: the sources and all caches on a Dev Drive in a dynamic VHDX on D:
# Each line: exp <id> <variant> <metric>=<value>
param(
  [int]$Rounds = 5,
  [string]$Out = "$env:RUNNER_TEMP\x3b-results.txt"
)
$ErrorActionPreference = 'Stop'
$Exp = 'x-win-devdrive'

$script:Rec = $true
function Emit($variant, $metric, $value) {
  if (-not $script:Rec) { return }
  $line = "exp $Exp $variant $metric=$value"
  Write-Output $line
  Add-Content -Path $Out -Value $line
}
function Note($text) {
  $line = "note $text"
  Write-Output $line
  Add-Content -Path $Out -Value $line
}
function Clean($path) {
  if (Test-Path $path) { cmd /c "rmdir /s /q `"$path`"" }
}

$cs = Get-CimInstance Win32_ComputerSystem
$os = Get-CimInstance Win32_OperatingSystem
Note "facts nproc=$($cs.NumberOfLogicalProcessors) mem_total_mb=$([int]($cs.TotalPhysicalMemory / 1MB)) os=$($os.Version)"
Note "facts go=$((go version) -replace ' ','_') node=$(node --version) npm=$(npm --version)"
Get-Volume | Where-Object DriveLetter | ForEach-Object { Note "facts volume $($_.DriveLetter) fs=$($_.FileSystem) size_gb=$([int]($_.Size / 1GB))" }

# The Dev Drive. New-VHD needs the Hyper-V module; diskpart is the fallback.
$vhd = 'D:\x3b-devdrive.vhdx'
$sw = [Diagnostics.Stopwatch]::StartNew()
$letter = $null
try {
  $disk = New-VHD -Path $vhd -SizeBytes 40GB -Dynamic | Mount-VHD -PassThru | Initialize-Disk -PartitionStyle GPT -PassThru
  Note 'facts vhd_tool=New-VHD'
} catch {
  Note "facts new_vhd_error=$($_.Exception.Message -replace ' ','_')"
  $script = "create vdisk file=`"$vhd`" maximum=40960 type=expandable`r`nselect vdisk file=`"$vhd`"`r`nattach vdisk`r`n"
  $dp = Join-Path $env:RUNNER_TEMP 'dp.txt'
  Set-Content -Path $dp -Value $script
  diskpart /s $dp | Out-Null
  $disk = Get-DiskImage -ImagePath $vhd | Get-Disk
  Initialize-Disk -Number $disk.Number -PartitionStyle GPT
  $disk = Get-Disk -Number $disk.Number
  Note 'facts vhd_tool=diskpart'
}
$part = New-Partition -DiskNumber $disk.Number -AssignDriveLetter -UseMaximumSize
$letter = $part.DriveLetter
Format-Volume -DriveLetter $letter -DevDrive -Confirm:$false -Force | Out-Null
$sw.Stop()
Note "facts devdrive_setup_ms=$($sw.ElapsedMilliseconds) letter=$letter"
Emit devdrive setup_ms $sw.ElapsedMilliseconds
$q = (fsutil devdrv query "${letter}:" 2>&1) -join ' '
Note "verify devdrv_query=$($q -replace '\s+','_')"
Note "verify fs=$((Get-Volume -DriveLetter $letter).FileSystem)"
$fl = (fltmc instances -v "${letter}:" 2>&1) -join ';'
Note "verify filters_devdrive=$($fl -replace '\s+','_')"
$fl = (fltmc instances -v 'D:' 2>&1) -join ';'
Note "verify filters_d=$($fl -replace '\s+','_')"

$roots = @{ off = 'D:\x3b'; devdrive = "${letter}:\x3b" }
$envs = @{
  off = @{ npm_config_cache = $null; GOCACHE = $null; GOMODCACHE = $null; TEMP = $env:TEMP; TMP = $env:TMP }
  devdrive = @{ npm_config_cache = "${letter}:\npm-cache"; GOCACHE = "${letter}:\go-build"; GOMODCACHE = "${letter}:\gomod"; TEMP = "${letter}:\tmp"; TMP = "${letter}:\tmp" }
}
New-Item -ItemType Directory -Force -Path "${letter}:\tmp" | Out-Null
function Use-Env($v) {
  foreach ($k in $envs[$v].Keys) {
    $val = $envs[$v][$k]
    if ($null -eq $val) { Remove-Item "Env:$k" -ErrorAction SilentlyContinue } else { Set-Item "Env:$k" $val }
  }
}

# The archive: 20,000 files of 200 bytes in 200 folders.
$gen = Join-Path $env:RUNNER_TEMP 'gen'
$tarFile = Join-Path $env:RUNNER_TEMP 'small.tar'
python -c "import os,sys; r=sys.argv[1]; [os.makedirs(os.path.join(r,'d%03d'%d),exist_ok=True) or [open(os.path.join(r,'d%03d'%d,'f%03d.txt'%f),'w').write('x'*200) for f in range(100)] for d in range(200)]" $gen
tar -cf $tarFile -C $gen .
Clean $gen

# Sources and warm caches for each variant.
foreach ($v in @('off', 'devdrive')) {
  Use-Env $v
  $r = $roots[$v]
  New-Item -ItemType Directory -Force -Path $r | Out-Null
  $nest = Join-Path $r 'nest'
  git init -q $nest
  git -C $nest fetch -q --depth 1 https://github.com/nestjs/nest.git 1d4240ead2bfd5535ed7b16c62303db80cc0eeaa
  git -C $nest checkout -q FETCH_HEAD
  Push-Location $nest
  npm ci --legacy-peer-deps --ignore-scripts --no-audit --no-fund --loglevel=error | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "npm ci (warm, $v) failed" }
  Pop-Location
  $cli = Join-Path $r 'cli'
  git init -q $cli
  git -C $cli fetch -q --depth 1 https://github.com/cli/cli.git 9171e63e7e6028db976bd064d9f65ce62c93d2ff
  git -C $cli checkout -q FETCH_HEAD
  Push-Location $cli
  go mod download
  if ($LASTEXITCODE -ne 0) { throw "go mod download ($v) failed" }
  Pop-Location
}
Note 'workload nestjs/nest@1d4240ead2bfd5535ed7b16c62303db80cc0eeaa npm ci; cli/cli@9171e63e7e6028db976bd064d9f65ce62c93d2ff go build ./cmd/gh cold; tar 20000 files'

# Round 0 warms the caches and is not recorded.
for ($i = 0; $i -le $Rounds; $i++) {
  $script:Rec = ($i -gt 0)
  foreach ($v in @('off', 'devdrive')) {
    Use-Env $v
    $r = $roots[$v]

    Push-Location (Join-Path $r 'nest')
    Clean 'node_modules'
    $sw = [Diagnostics.Stopwatch]::StartNew()
    npm ci --legacy-peer-deps --ignore-scripts --no-audit --no-fund --prefer-offline --loglevel=error | Out-Null
    $sw.Stop()
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed ($v)" }
    Pop-Location
    Emit $v npm_ci_ms $sw.ElapsedMilliseconds

    $dest = Join-Path $r 'x'
    Clean $dest
    New-Item -ItemType Directory -Path $dest | Out-Null
    $sw = [Diagnostics.Stopwatch]::StartNew()
    tar -xf $tarFile -C $dest
    $sw.Stop()
    if ($LASTEXITCODE -ne 0) { throw "tar failed ($v)" }
    Emit $v extract_ms $sw.ElapsedMilliseconds

    Push-Location (Join-Path $r 'cli')
    go clean -cache
    $sw = [Diagnostics.Stopwatch]::StartNew()
    go build -o gh.exe ./cmd/gh
    $sw.Stop()
    if ($LASTEXITCODE -ne 0) { throw "go build failed ($v)" }
    Pop-Location
    Emit $v go_build_ms $sw.ElapsedMilliseconds
  }
}
Use-Env off
Note "verify gocache_off=$((go env GOCACHE) -replace ' ','_')"
Use-Env devdrive
Note "verify gocache_devdrive=$((go env GOCACHE) -replace ' ','_') npm_cache=$((npm config get cache) -replace ' ','_')"
