# THROWAWAY audit probe (verify 6.45.0). Installs 6.43.1 as a user does, makes a project, updates
# to 6.45.0 over it with the published setup, checks the old project, runs the E2E command-line
# repros on the installed program, a pipe without PYTHONUTF8, the project export, and uninstalls.
param([string]$Rel, [string]$Work, [string]$Py)
$ErrorActionPreference = "Continue"
function Say($t) { Write-Host "V645W $t" }
function Uninst() {
  Get-ChildItem HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall, HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall, HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall -ErrorAction SilentlyContinue |
    ForEach-Object { Get-ItemProperty $_.PSPath } | Where-Object { $_.DisplayName -like "*Harness Design Studio*" }
}
New-Item -ItemType Directory $Work -Force | Out-Null

# 1. 6.43.1 as a first install (default folder, current user)
$p = Start-Process -FilePath "$Rel\6.43.1\harness-design-studio-6.43.1-windows-x86_64-setup.exe" -Wait -PassThru -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/CURRENTUSER',"/LOG=$Work\setup-643.log"
Say "setup 6.43.1 exit $($p.ExitCode)"
$u = @(Uninst); Say "uninstall entries after 6.43.1: $($u.Count) $($u | ForEach-Object { $_.DisplayName + ' | ' + $_.DisplayVersion + ' | ' + $_.InstallLocation })"
$app = $u[0].InstallLocation.TrimEnd('\')
$exe = Join-Path $app "harness-design-studio.exe"
Say "old version: $(& $exe --version 2>&1)"
$ex = Join-Path $app "_internal\hds\examples"
Copy-Item -Recurse "$ex\flatsat" "$Work\proj"
& $exe export --project "$Work\proj" *> "$Work\export-643.txt"; Say "6.43.1 export --project exit $LASTEXITCODE"
Get-Content "$Work\export-643.txt" | Select-Object -Last 5 | ForEach-Object { Say "  $_" }

# 2. update to 6.45.0 over it
$p = Start-Process -FilePath "$Rel\6.45.0\harness-design-studio-6.45.0-windows-x86_64-setup.exe" -Wait -PassThru -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/CURRENTUSER',"/LOG=$Work\setup-645.log"
Say "setup 6.45.0 (update) exit $($p.ExitCode)"
$u = @(Uninst); Say "uninstall entries after update: $($u.Count) $($u | ForEach-Object { $_.DisplayName + ' | ' + $_.DisplayVersion + ' | ' + $_.InstallLocation })"
$app2 = $u[0].InstallLocation.TrimEnd('\'); $exe = Join-Path $app2 "harness-design-studio.exe"
Say "same folder: $($app -eq $app2); new version: $(& $exe --version 2>&1)"
$stale = Get-ChildItem -Recurse $app2 -Filter "*6.43.1*" -ErrorAction SilentlyContinue | Select-Object -First 5
Say "files naming 6.43.1 left in the folder: $(@($stale).Count) $($stale.FullName)"

# 3. the 6.43.1 project in 6.45.0
& $exe export --check "$Work\proj" *> "$Work\check.txt"; Say "6.45.0 export --check on the 6.43.1 outputs exit $LASTEXITCODE"
Get-Content "$Work\check.txt" | Select-Object -First 8 | ForEach-Object { Say "  $_" }
& $exe drc --project "$Work\proj" *> "$Work\drc.txt"; Say "6.45.0 drc --project on the 6.43.1 project exit $LASTEXITCODE"
Get-Content "$Work\drc.txt" | Select-Object -Last 4 | ForEach-Object { Say "  $_" }
$t = Get-Date
& $exe export --project "$Work\proj" *> "$Work\export-645.txt"; Say "6.45.0 export --project exit $LASTEXITCODE in $([int]((Get-Date)-$t).TotalSeconds) s"
Get-Content "$Work\export-645.txt" | Select-Object -Last 6 | ForEach-Object { Say "  $_" }
& $exe export --check "$Work\proj" *> "$Work\check2.txt"; Say "export --check after the 6.45.0 export exit $LASTEXITCODE"
Get-Content "$Work\check2.txt" | Select-Object -Last 3 | ForEach-Object { Say "  $_" }

# 4. a pipe and a file without PYTHONUTF8 (WALKWIN-01 class)
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
& $exe drc --project "$Work\proj" > "$Work\pipe.txt" 2>&1; Say "drc --project > file without PYTHONUTF8 exit $LASTEXITCODE; charmap errors: $(@(Select-String -Path "$Work\pipe.txt" -Pattern 'charmap|UnicodeEncodeError').Count)"
& $exe blocks check "$Work\proj" | Out-String | Out-Null; Say "blocks check | pipe exit $LASTEXITCODE"

# 5. the E2E command-line repros on the installed program
$env:PYTHONUTF8 = "1"
& $Py "$PSScriptRoot\cli_repros.py" $exe "$Work\repros" --examples $ex *> "$Work\repros.txt"; Say "cli_repros exit (FAIL count) $LASTEXITCODE"
Get-Content "$Work\repros.txt" | ForEach-Object { Say "  $_" }

# 6. uninstall
$p = Start-Process -FilePath (Join-Path $app2 "unins000.exe") -Wait -PassThru -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'
Start-Sleep 5
Say "uninstall exit $($p.ExitCode); folder left: $(Test-Path $app2); entries left: $(@(Uninst).Count)"
