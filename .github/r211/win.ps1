# THROWAWAY (R211 of ROADMAP-6.45): a first-time Windows user. Install the setup .exe built from
# master with its wizard, see the first start, then build a new project from scratch in the
# Workbench (walk.py, in-process, the Graphviz of the install), close it by a session end (the
# setup run again over it), and use the installed command line on the project. Findings only.
# Windows PowerShell 5.1 (UI Automation). Usage: win.ps1 -Src DIR -Dist DIR -Platform windows|offscreen
param([string]$Src, [string]$Dist, [string]$Platform, [string]$Py)
$ErrorActionPreference = 'Continue'
$Out = Join-Path $env:RUNNER_TEMP 'walk'
New-Item -ItemType Directory -Force $Out | Out-Null
$Setup = (Get-ChildItem $Dist -Filter '*-windows-x86_64-setup.exe' | Select-Object -First 1).FullName
$Sat = Join-Path $env:USERPROFILE 'Documents\sat'

function Say($t) { Write-Host ""; Write-Host "=== $(Get-Date -Format HH:mm:ss) $t" }

Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
function Shot($name) {
  try {
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $f = Join-Path $Out "shots\$name.png"; New-Item -ItemType Directory -Force (Split-Path $f) | Out-Null
    $bmp.Save($f, [System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()
    Write-Host "  screen shot $name ($($b.Width)x$($b.Height))"
  } catch { Write-Host "screenshot $name failed: $_" }
}
$UIA = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]
$TrueCond = [System.Windows.Automation.Condition]::TrueCondition
function TopWindows([int[]]$pids) { $UIA::RootElement.FindAll($TS::Children, $TrueCond) | Where-Object { $pids -contains $_.Current.ProcessId } }
function SetupPids { @(Get-Process | Where-Object { $_.ProcessName -like '*setup*' -or $_.ProcessName -like '_iu*' } | ForEach-Object { $_.Id }) }
function Dump($w) {
  "window: '$($w.Current.Name)' class $($w.Current.ClassName) pid $($w.Current.ProcessId)"
  $w.FindAll($TS::Descendants, $TrueCond) | ForEach-Object {
    $c = $_.Current
    if ($c.Name -and -not $c.IsOffscreen) { "  [$($c.ControlType.ProgrammaticName -replace 'ControlType.','')] $($c.Name)" }
  } | Select-Object -First 45
}
$Wsh = New-Object -ComObject WScript.Shell
function Keys($w, $keys) {
  $null = $Wsh.AppActivate([int]$w.Current.ProcessId); Start-Sleep -Milliseconds 400
  try { $w.SetFocus() } catch {}
  $Wsh.SendKeys($keys); Write-Host "  keys: $keys"
}
function Gui { @(Get-Process -Name 'harness-design-studio-gui' -ErrorAction SilentlyContinue) }

function Entry {
  foreach ($k in 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall', 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall') {
    if (Test-Path $k) {
      foreach ($s in (Get-ChildItem $k)) {
        $p = Get-ItemProperty $s.PSPath
        if ($p.DisplayName -like '*Harness Design Studio*') { return $p }
      }
    }
  }
  return $null
}

# ---- 1. the setup wizard, page by page, Enter on each (the defaults a first-time user takes) ----
function Wizard {
  Say "1. the setup wizard of $(Split-Path -Leaf $Setup) ($([int]((Get-Item $Setup).Length / 1MB)) MB), Enter on each page"
  $t0 = Get-Date
  $p = Start-Process -FilePath $Setup -ArgumentList "/LOG=$Out\wizard.log" -PassThru
  $seen = ''; $stuck = 0; $finish = $null
  for ($i = 1; $i -le 120; $i++) {
    Start-Sleep -Seconds 2
    $sp = SetupPids
    if (-not $sp -and $p.HasExited) { Write-Host "setup ended, exit $($p.ExitCode) after $([int]((Get-Date) - $t0).TotalSeconds) s"; break }
    $ws = @(TopWindows $sp)
    if (-not $ws) { continue }
    $text = ($ws | ForEach-Object { Dump $_ }) -join "`n"
    if ($text -eq $seen) { $stuck++; if ($stuck -lt 3) { continue } } else { $stuck = 0 }
    $seen = $text
    Write-Host "--- page at $([int]((Get-Date) - $t0).TotalSeconds) s"
    Shot "wizard-$i"
    Write-Host $text
    # the progress pages: wait (the heading line is exactly "Installing" or "Extracting files")
    if (($text -match '(?m)\] (Installing|Extracting files)\s*$') -or ($text -like '*Please wait while Setup installs*')) { continue }
    if ($text -like '*I accept the agreement*') { Keys $ws[0] '%a'; Start-Sleep 1 }
    if ($text -like '*Finish*') { $finish = Get-Date }
    Keys $ws[0] '{ENTER}'
  }
  Write-Host "wizard took $([int]((Get-Date) - $t0).TotalSeconds) s"
  Select-String -Path "$Out\wizard.log" -Pattern 'install mode:|Install mode root|Dest filename: .*harness-design-studio-gui.exe|Error|Failed|Running|PATH' | Select-Object -First 20 | ForEach-Object { "  log: " + $_.Line }
  return $finish
}

$finish = Wizard
$e = Entry
if (-not $e) { Write-Host "R211-FINDING: no uninstall entry after the wizard"; exit 0 }
$App = $e.InstallLocation.TrimEnd('\')
Write-Host "installed $($e.DisplayVersion) at $App (admin mode $($e.'Inno Setup: Setup Admin Mode'))"
Get-ChildItem $App | ForEach-Object { "  $($_.Name)" }

# ---- 2. the first start (the Finish page starts the Workbench when its box is ticked) ----
Say "2. the first start after Finish"
$g = $null
for ($i = 0; $i -lt 40; $i++) { $g = Gui | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1; if ($g) { break }; Start-Sleep -Milliseconds 500 }
if ($g) {
  if ($finish) { Write-Host "Workbench window $([math]::Round(((Get-Date) - $finish).TotalSeconds, 1)) s after Enter on Finish (poll 0.5 s)" }
  Start-Sleep 4
  Shot "first-start"
  TopWindows @($g.Id) | ForEach-Object { Dump $_ }
  $g.CloseMainWindow() | Out-Null; Start-Sleep 4; if (-not $g.HasExited) { Write-Host "R211-NOTE: the Workbench did not close on WM_CLOSE: stopped"; Stop-Process -Id $g.Id -Force }
} else {
  Write-Host "no Workbench after Finish: start it from the Start menu shortcut"
  $lnk = Get-ChildItem -Recurse "$env:APPDATA\Microsoft\Windows\Start Menu\Programs", "$env:ProgramData\Microsoft\Windows\Start Menu\Programs" -Filter *.lnk -ErrorAction SilentlyContinue | Where-Object { $_.FullName -like '*Harness Design Studio*' } | Select-Object -First 1
  Write-Host "shortcut: $($lnk.FullName)"
  $t = Get-Date
  if ($lnk) { Start-Process $lnk.FullName }
  for ($i = 0; $i -lt 60; $i++) { $g = Gui | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1; if ($g) { break }; Start-Sleep -Milliseconds 500 }
  if ($g) { Write-Host "window after $([math]::Round(((Get-Date) - $t).TotalSeconds,1)) s"; Start-Sleep 4; Shot "first-start"; TopWindows @($g.Id) | ForEach-Object { Dump $_ }; $g.CloseMainWindow() | Out-Null; Start-Sleep 4; if (-not $g.HasExited) { Stop-Process -Id $g.Id -Force } }
}
Get-ChildItem -Recurse (Join-Path $env:APPDATA 'harness-design-studio') -ErrorAction SilentlyContinue | ForEach-Object { "  settings: $($_.FullName)" }

# ---- 3. a new terminal ----
Say "3. a new terminal: hds --version"
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$t = Get-Date; $v = (cmd /c "hds --version 2>&1") | Select-Object -Last 1
Write-Host "hds --version: $v in $([int]((Get-Date) - $t).TotalMilliseconds) ms; where: $((cmd /c 'where hds 2>nul') -join ', ')"
Write-Host "dot in the install: $((Get-ChildItem -Recurse $App -Filter dot.exe | Select-Object -First 1).FullName)"

# ---- 4. the walk: a new project from scratch in one Workbench (in-process, this commit's code) ----
Say "4. the walk ($Platform), PATH = System32 + the bin and Graphviz folders of the install"
$dotDir = (Get-ChildItem -Recurse $App -Filter dot.exe | Select-Object -First 1).DirectoryName
$py = $Py
Write-Host "python: $py"; & $py -c "import PySide6, hds; print('PySide6', PySide6.__version__, 'hds', hds.__file__)"
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot;$App\bin;$dotDir"
$env:QT_QPA_PLATFORM = $Platform
$env:WALK_OUT = $Out
$marker = Join-Path $env:RUNNER_TEMP 'walk.marker'
$env:WALK_MARKER = $marker
if ($Platform -eq 'windows') {
  $env:WALK_SESSION_END = '1'
  $env:WALK_DLL = (Get-ChildItem -Recurse $App -Filter cdt.dll | Select-Object -First 1).FullName
}
$t0 = Get-Date
$wp = Start-Process -FilePath $py -ArgumentList "`"$Src\.github\r211\walk.py`"" -PassThru -RedirectStandardOutput "$Out\walk.out" -RedirectStandardError "$Out\walk.err"
for ($i = 0; $i -lt 900; $i++) {
  if ($wp.HasExited) { break }
  if ($Platform -eq 'windows' -and (Test-Path $marker)) { break }
  Start-Sleep 2
}
Write-Host "walk part done after $([int]((Get-Date) - $t0).TotalSeconds) s; exited: $($wp.HasExited)"

# ---- 5. the session end: the setup run again over the Workbench with an unsaved edit ----
if ($Platform -eq 'windows' -and (Test-Path $marker) -and -not $wp.HasExited) {
  Say "5. session end: the same setup again, silent, over the running Workbench with an unsaved edit"
  $h5 = Join-Path $Sat 'harness-5.yml'
  $hash0 = (Get-FileHash $h5).Hash
  Start-Sleep 3
  Shot "session-before"
  $t = Get-Date
  $sp = Start-Process -FilePath $Setup -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$Out\setup-again.log" -Wait -PassThru
  Write-Host "setup again: exit $($sp.ExitCode) in $([int]((Get-Date) - $t).TotalSeconds) s"
  Select-String -Path "$Out\setup-again.log" -Pattern 'RestartManager|Shutting|Restart|in use|Error|Failed' | Select-Object -First 20 | ForEach-Object { "  log: " + $_.Line }
  for ($i = 0; $i -lt 60 -and -not $wp.HasExited; $i++) { Start-Sleep 1 }
  if ($wp.HasExited) { Write-Host "the walk Workbench ended (exit $($wp.ExitCode))" } else { Write-Host "R211-FINDING: the walk Workbench still runs after the setup"; Shot "session-after"; TopWindows @($wp.Id) | ForEach-Object { Dump $_ }; Stop-Process -Id $wp.Id -Force }
  Write-Host "autosave copy next to harness-5.yml: $(Test-Path "$h5.autosave")"
  Write-Host "harness-5.yml written by the session end: $((Get-FileHash $h5).Hash -ne $hash0)"
  Get-ChildItem -Recurse (Join-Path $env:APPDATA 'harness-design-studio') -ErrorAction SilentlyContinue | ForEach-Object { "  settings: $($_.FullName)" }
  # the next start: the installed Workbench on that harness offers the copy
  Say "5b. the installed Workbench opens harness-5.yml again"
  $env:Path = "$env:SystemRoot\System32;$env:SystemRoot"
  Remove-Item Env:QT_QPA_PLATFORM
  $t = Get-Date
  $gp = Start-Process -FilePath (Join-Path $App 'harness-design-studio-gui.exe') -ArgumentList "`"$h5`"" -PassThru
  for ($i = 0; $i -lt 60; $i++) { Start-Sleep -Milliseconds 500; $ws = @(TopWindows @($gp.Id)); if ($ws.Count -ge 1) { break } }
  Write-Host "first window after $([math]::Round(((Get-Date) - $t).TotalSeconds,1)) s"
  Start-Sleep 5
  Shot "reopen"
  TopWindows @($gp.Id) | ForEach-Object { Dump $_ }
  Stop-Process -Id $gp.Id -Force
} else {
  for ($i = 0; $i -lt 300 -and -not $wp.HasExited; $i++) { Start-Sleep 2 }
  if (-not $wp.HasExited) { Stop-Process -Id $wp.Id -Force; Write-Host "walk stopped (timeout)" }
}
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue

# ---- 6. the installed command line on the new project ----
Say "6. the installed command line on Documents\sat, PATH = System32 + the bin folder of the install"
$env:Path = "$env:SystemRoot\System32;$App\bin"
Push-Location $Sat
foreach ($c in @(
  @('drc', '--project', '.'),
  @('blocks', 'verify', '.'),
  @('wires', '--project', '.', '--link', 'IF-5'),
  @('drc', '--project', '.', '--to-fill-in'),
  @('rename-signal', '+28V_CAM', '+28V_CAMERA', '--project', '.', '--dry-run'),
  @('export', '--project', '.', '--check'),
  @('export', '--project', '.', '--pdf', '--overview-pdf'),
  @('diff', '--project', '.', '--rev', 'CDR')
)) {
  $t = Get-Date
  Write-Host "--- harness-design-studio $($c -join ' ')"
  & harness-design-studio.cmd @c 2>&1 | Select-Object -First 30 | ForEach-Object { "  $_" }
  Write-Host "  exit $LASTEXITCODE, $([int]((Get-Date) - $t).TotalMilliseconds) ms"
}
Pop-Location
Get-ChildItem $Sat | ForEach-Object { "  sat: $($_.Name) $($_.Length)" }
exit 0
