<#
  ff installer for Windows.   Run from the ff folder:

      powershell -ExecutionPolicy Bypass -File .\install.ps1

  Options:
      -NoKeys     skip the key questions (fill them in later with: ff keys)
      -NoPath     do not add this folder to your user PATH
      -SkipTests  do not run the offline self-tests at the end
      -Uninstall  remove this folder from your user PATH and delete venv\ (keys.json is kept)

  Safe to run again: it never overwrites keys.json and only adds what is missing.
#>
param([switch]$NoKeys, [switch]$NoPath, [switch]$SkipTests, [switch]$Uninstall)
# Continue (not Stop): Windows PowerShell 5.1 turns any stderr line of a native tool into a
# fatal error under Stop. Every native call below checks $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Here

function Step($t) { Write-Host "`n== $t" -ForegroundColor Cyan }
function Die($t)  { Write-Host "ERROR: $t" -ForegroundColor Red; exit 1 }

function Get-UserPath { [Environment]::GetEnvironmentVariable("Path", "User") }
function Has-Here($p) { ($p -split ";") | Where-Object { $_.TrimEnd("\") -ieq $Here.TrimEnd("\") } }

if ($Uninstall) {
    Step "Uninstall"
    $p = Get-UserPath
    if ($p -and (Has-Here $p)) {
        $new = (($p -split ";") | Where-Object { $_ -and ($_.TrimEnd("\") -ine $Here.TrimEnd("\")) }) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $new, "User")
        Write-Host "Removed $Here from your user PATH."
    }
    if (Test-Path "$Here\venv") { & "$Here\venv\Scripts\python.exe" -X utf8 "$Here\ff.py" stop *> $null; Remove-Item "$Here\venv" -Recurse -Force; Write-Host "Deleted venv\." }
    Write-Host "keys.json, run\ and cache\ were kept. Delete the folder to remove everything."
    exit 0
}

Step "1/5 Python 3.10 or newer"
$py = $null; $pyArgs = @()
foreach ($c in @(@("py", "-3"), @("python"), @("python3"))) {
    $exe = $c[0]; $pre = @($c | Select-Object -Skip 1)
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    $v = & $exe @pre -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -eq 0 -and $v -match '^\d+\.\d+$' -and [version]$v -ge [version]"3.10") { $py = $exe; $pyArgs = $pre; break }
}
if (-not $py) { Die "Python 3.10+ not found. Install it from https://www.python.org/downloads/ (tick 'Add to PATH'), then run this again." }
Write-Host "Using: $py $($pyArgs -join ' ') ($v)"

Step "2/5 Private Python folder (venv)"
if (-not (Test-Path "$Here\venv\Scripts\python.exe")) {
    & $py @pyArgs -m venv "$Here\venv"
    if ($LASTEXITCODE -ne 0) { Die "Could not create venv." }
}
$vpy = "$Here\venv\Scripts\python.exe"
& $vpy -m pip install --disable-pip-version-check -q --upgrade pip
& $vpy -m pip install --disable-pip-version-check -q -r "$Here\requirements-lock.txt"
if ($LASTEXITCODE -ne 0) { Die "Package install failed. Check your internet connection and run this again." }
Write-Host "Packages installed."

Step "3/5 Keys (all optional)"
if (-not (Test-Path "$Here\keys.json")) { Copy-Item "$Here\keys.example.json" "$Here\keys.json"; Write-Host "Made keys.json with blank values." }
if ($NoKeys) { Write-Host "Skipped. Fill them in later with: ff keys" }
else { & $vpy -X utf8 "$Here\ff.py" keys }

Step "4/5 The 'ff' command"
if ($NoPath) { Write-Host "Skipped. Run it as: $Here\ff.cmd" }
else {
    $p = Get-UserPath
    if (-not ($p -and (Has-Here $p))) {
        [Environment]::SetEnvironmentVariable("Path", (@($p, $Here) | Where-Object { $_ }) -join ";", "User")
        Write-Host "Added $Here to your user PATH. Open a NEW terminal to use 'ff'."
    } else { Write-Host "Already on your PATH." }
}

Step "5/5 Check"
& $vpy -X utf8 "$Here\ff.py" doctor
if (-not $SkipTests) {
    Write-Host "`nRunning offline self-tests (about 20 s)..."
    & $vpy -X utf8 "$Here\ff.py" test 2>&1 | Select-Object -Last 2
    if ($LASTEXITCODE -ne 0) { Die "Self-tests failed. Please report the output above." }
}
Write-Host "`nDone. In a new terminal try:  ff research `"usability testing methods`"" -ForegroundColor Green
