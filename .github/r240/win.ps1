# THROWAWAY (R240 of ROADMAP-6.44): install the published 6.37.0 setup, use it, then run the
# 6.38.0 rehearsal setup over it, and look at what the user is left with. Findings only, nothing
# is published. Windows PowerShell 5.1 (for UI Automation). Usage:
#   win.ps1 -Scenario user|machine|customdir|running|mix|wizard|back -Old DIR -New DIR -Src DIR
param([string]$Scenario, [string]$Old, [string]$New, [string]$Src)
$ErrorActionPreference = 'Continue'
$VOld = '6.40.1'; $VNew = '6.41.0'
$SetupOld = Join-Path $Old "harness-design-studio-$VOld-windows-x86_64-setup.exe"
$SetupNew = Join-Path $New "harness-design-studio-$VNew-windows-x86_64-setup.exe"
$Work = Join-Path $env:RUNNER_TEMP 'work'
$Settings = Join-Path $env:APPDATA 'harness-design-studio'
$Ini = Join-Path $Settings 'Workbench.ini'
$script:Fails = 0
New-Item -ItemType Directory -Force $Work | Out-Null
Copy-Item -Recurse -Force (Join-Path $Src 'src\hds\examples\*') $Work

function Say($t) { Write-Host ""; Write-Host "=== $t" }
function Ok($t) { Write-Host "R240-OK: $t" }
function Bad($t) { Write-Host "R240-FINDING: $t"; Write-Host "::warning::$t"; $script:Fails++ }

function Setup($exe, [string[]]$extra, $tag) {
  $log = Join-Path $env:RUNNER_TEMP "setup-$tag.log"
  $a = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$log") + $extra
  $t = Get-Date
  $p = Start-Process -FilePath $exe -ArgumentList $a -Wait -PassThru
  Write-Host ("setup {0} {1}: exit {2} in {3:n0} s" -f $tag, ($extra -join ' '), $p.ExitCode, ((Get-Date) - $t).TotalSeconds)
  Select-String -Path $log -Pattern 'install mode:|Install mode root|RestartManager|Shutting|Restart|reboot|in use|Error|Failed|Will append|new uninstall log|Deleting dir|Uninstall' |
    Select-Object -First 25 | ForEach-Object { Write-Host ("  log: " + $_.Line) }
  return $p.ExitCode
}

function Entries {
  $out = @()
  foreach ($hive in 'HKCU:', 'HKLM:') {
    foreach ($k in "$hive\Software\Microsoft\Windows\CurrentVersion\Uninstall", "$hive\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall") {
      if (Test-Path $k) {
        Get-ChildItem $k | ForEach-Object {
          $p = Get-ItemProperty $_.PSPath
          if ($p.DisplayName -like '*Harness Design Studio*') {
            $out += [pscustomobject]@{ Hive = $hive; Key = $_.PSChildName; Version = $p.DisplayVersion; Location = $p.InstallLocation; Mode = $p.'Inno Setup: Setup Admin Mode' }
          }
        }
      }
    }
  }
  return $out
}

function PathEntries {
  $u = [Environment]::GetEnvironmentVariable('Path', 'User'); $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
  ($m -split ';' | Where-Object { $_ -like '*arness*' } | ForEach-Object { "machine PATH: $_" })
  ($u -split ';' | Where-Object { $_ -like '*arness*' } | ForEach-Object { "user PATH: $_" })
}

function Shortcuts {
  $sh = New-Object -ComObject WScript.Shell
  foreach ($root in "$env:APPDATA\Microsoft\Windows\Start Menu\Programs", "$env:ProgramData\Microsoft\Windows\Start Menu\Programs") {
    Get-ChildItem -Recurse $root -Filter *.lnk -ErrorAction SilentlyContinue | Where-Object { $_.FullName -like '*Harness Design Studio*' } |
      ForEach-Object { "shortcut: $($_.FullName) -> $($sh.CreateShortcut($_.FullName).TargetPath)" }
  }
}

function State($t) {
  Say "state: $t"
  Entries | ForEach-Object { "uninstall entry: $($_.Hive) $($_.Key) version $($_.Version) at $($_.Location) adminmode=$($_.Mode)" }
  PathEntries
  Shortcuts
}

function NewTerminal {
  # a new terminal: the PATH of the machine, then the PATH of the user, from the registry
  $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
  $w = (cmd /c "where hds 2>nul") ; $w | ForEach-Object { Write-Host "where hds: $_" }
  $v = (cmd /c "hds --version 2>&1") | Select-Object -Last 1
  Write-Host "hds --version in a new terminal: $v"
  return "$v"
}

function TreeOf($dir) {
  if (-not (Test-Path $dir)) { return @() }
  $base = (Resolve-Path $dir).Path.TrimEnd('\') + '\'
  Get-ChildItem -Recurse -Force $dir | ForEach-Object { $_.FullName.Substring($base.Length) } | Sort-Object
}

function ZipTree {
  $zip = Join-Path $New "harness-design-studio-$VNew-windows-x86_64.zip"
  $py = "import zipfile,sys`nz=zipfile.ZipFile(sys.argv[1])`ns=set()`nfor n in z.namelist():`n  p=n.split('/',1)[1].rstrip('/') if '/' in n else ''`n  parts=p.split('/')`n  for i in range(1,len(parts)+1):`n    q='\\'.join(parts[:i])`n    q and s.add(q)`nprint('\n'.join(sorted(s)))"
  $f = Join-Path $env:RUNNER_TEMP 'ziptree.py'; Set-Content -Path $f -Value $py -Encoding ascii
  python $f $zip
}

function CheckFolder($app) {
  Say "the program folder $app after the update"
  $have = TreeOf $app
  $want = ZipTree
  $extra = Compare-Object -ReferenceObject $want -DifferenceObject $have | Where-Object { $_.SideIndicator -eq '=>' } | ForEach-Object { $_.InputObject } | Where-Object { $_ -notlike 'unins000.*' }
  $missing = Compare-Object -ReferenceObject $want -DifferenceObject $have | Where-Object { $_.SideIndicator -eq '<=' } | ForEach-Object { $_.InputObject }
  Write-Host "entries: $($have.Count) (the $VNew zip: $($want.Count))"
  if ($extra) { $extra | Select-Object -First 30 | ForEach-Object { "  not in $VNew : $_" }; Bad "$($extra.Count) files or folders in $app that $VNew does not have (left from $VOld)" } else { Ok "nothing of $VOld left in $app" }
  if ($missing) { $missing | Select-Object -First 30 | ForEach-Object { "  missing: $_" }; Bad "$($missing.Count) files of $VNew missing in $app after the update" } else { Ok "every file of $VNew is in $app" }
}

function Gui($exe, $file, $secs) {
  $p = Start-Process -FilePath $exe -ArgumentList "`"$file`"" -PassThru
  Start-Sleep -Seconds $secs
  if ($p.HasExited) { Write-Host "the Workbench stopped by itself, exit $($p.ExitCode)" } else { $p.CloseMainWindow() | Out-Null; Start-Sleep 3; if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force } }
}

function Seed($app) {
  Say "seed with ${VOld}: open a harness in the Workbench, save a team standard, an unsaved copy"
  Gui (Join-Path $app 'harness-design-studio-gui.exe') (Join-Path $Work 'power_lead.yml') 25
  if (Test-Path $Ini) { Ok "settings file written by $VOld"; Get-Content $Ini } else { Bad "$VOld wrote no settings file $Ini" }
  & (Join-Path $app 'bin\harness-design-studio.cmd') standard save TEAM --config (Join-Path $Work 'project\config') --version 1 --description 'R240 walk'
  New-Item -ItemType Directory -Force (Join-Path $Settings 'unsaved') | Out-Null
  Copy-Item (Join-Path $Work 'signal_pair.yml') (Join-Path $Settings 'unsaved\untitled-20261226-040000-1.yml.autosave')
  $script:Before = Get-ChildItem -Recurse -File $Settings | ForEach-Object { "$($_.FullName) $((Get-FileHash $_.FullName).Hash)" }
}

function After($app) {
  Say "user data after the update"
  $now = Get-ChildItem -Recurse -File $Settings | ForEach-Object { "$($_.FullName) $((Get-FileHash $_.FullName).Hash)" }
  if (Compare-Object $script:Before $now) { Compare-Object $script:Before $now; Bad "the settings folder changed during the update" } else { Ok "settings folder byte-equal after the update" }
  $v = (& (Join-Path $app 'bin\harness-design-studio.cmd') --version 2>&1) | Select-Object -Last 1
  if ("$v" -like "*$VNew*") { Ok "the installed command says $VNew" } else { Bad "the installed command says '$v', not $VNew" }
  $l = (& (Join-Path $app 'bin\harness-design-studio.cmd') standard list 2>&1) -join "`n"; Write-Host $l
  if ($l -like '*TEAM*') { Ok "$VNew lists the team standard saved by $VOld" } else { Bad "$VNew does not list the team standard TEAM of $VOld" }
  Gui (Join-Path $app 'harness-design-studio-gui.exe') (Join-Path $Work 'signal_pair.yml') 25
  Get-Content $Ini
  $t = Get-Content -Raw $Ini
  if ($t -like '*signal_pair*' -and $t -like '*power_lead*') { Ok "$VNew kept the recent file of $VOld and added its own" } else { Bad "recent files after ${VNew}: the $VOld entry is gone" }
  $v = NewTerminal
  if ($v -like "*$VNew*") { Ok "hds in a new terminal is $VNew" } else { Bad "hds in a new terminal runs '$v', not $VNew" }
}

function FrozenCheck($app, $tag) {
  Say "release_check --frozen on the updated install ($tag)"
  $env:QT_QPA_PLATFORM = 'offscreen'
  $log = Join-Path $env:RUNNER_TEMP "rc-$tag.log"
  python (Join-Path $Src 'tools\release_check.py') --frozen --version $VNew --work (Join-Path $env:RUNNER_TEMP "w-$tag") --hds (Join-Path $app 'bin\harness-design-studio.cmd') --wireviz (Join-Path $app 'bin\wireviz.cmd') *> $log
  $rc = $LASTEXITCODE
  Remove-Item Env:QT_QPA_PLATFORM
  if ($rc -eq 0) { Ok "release_check ${tag}: $((Get-Content $log)[-1])" } else { Get-Content $log | Select-Object -Last 30; Bad "release_check --frozen fails on the updated install ($tag)" }
}

function Uninstall($app) {
  Say "uninstall of the updated install"
  $p = Start-Process -FilePath (Join-Path $app 'unins000.exe') -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
  Start-Sleep 5
  Write-Host "uninstall exit $($p.ExitCode)"
  if (Test-Path $app) { TreeOf $app | Select-Object -First 20 | ForEach-Object { "  left: $_" }; Bad "$app is still there after uninstalling an updated install" } else { Ok "the program folder is gone" }
  State 'after uninstall'
  if (Entries) { Bad "an uninstall entry is left after uninstalling an updated install" }
  if (PathEntries) { Bad "a PATH entry is left after uninstalling an updated install" }
  if (Shortcuts) { Bad "a Start menu shortcut is left after uninstalling an updated install" }
  Write-Host "the settings folder after uninstall:"; Get-ChildItem -Recurse $Settings -ErrorAction SilentlyContinue | ForEach-Object { "  $($_.FullName)" }
}

# ---- screenshots and the wizard (UI Automation) -------------------------------------------------
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
function Shot($name) {
  try {
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $f = Join-Path $env:RUNNER_TEMP "$name.png"; $bmp.Save($f, [System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()
    $s = [Convert]::ToBase64String([IO.File]::ReadAllBytes($f))
    Write-Host "R240-PNG-BEGIN $name $($b.Width)x$($b.Height)"
    for ($i = 0; $i -lt $s.Length; $i += 4000) { Write-Host ("R240-PNG " + $s.Substring($i, [Math]::Min(4000, $s.Length - $i))) }
    Write-Host "R240-PNG-END $name"
  } catch { Write-Host "screenshot $name failed: $_" }
}

$UIA = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]
$TrueCond = [System.Windows.Automation.Condition]::TrueCondition
function TopWindows([int[]]$pids) {
  $UIA::RootElement.FindAll($TS::Children, $TrueCond) | Where-Object { $pids -contains $_.Current.ProcessId }
}
function SetupPids { @(Get-Process | Where-Object { $_.ProcessName -like '*setup*' -or $_.ProcessName -like 'unins*' -or $_.ProcessName -like '_iu*' } | ForEach-Object { $_.Id }) }
function Dump($w) {
  "window: '$($w.Current.Name)' class $($w.Current.ClassName) pid $($w.Current.ProcessId)"
  $w.FindAll($TS::Descendants, $TrueCond) | ForEach-Object {
    $c = $_.Current
    if ($c.Name -and -not $c.IsOffscreen) { "  [$($c.ControlType.ProgrammaticName -replace 'ControlType.','')] $($c.Name)" }
  } | Select-Object -First 40
}
$Wsh = New-Object -ComObject WScript.Shell
function Keys($w, $keys) {
  $null = $Wsh.AppActivate([int]$w.Current.ProcessId); Start-Sleep -Milliseconds 400
  try { $w.SetFocus() } catch {}
  $Wsh.SendKeys($keys); "  keys: $keys"
}
function Wizard($exe, $tag, [int[]]$watch) {
  Say "the setup wizard of $tag, page by page"
  $p = Start-Process -FilePath $exe -ArgumentList "/LOG=$env:RUNNER_TEMP\wizard-$tag.log" -PassThru
  $seen = ''
  $closing = 0; $acted = $false
  for ($i = 1; $i -le 150; $i++) {
    Start-Sleep -Seconds 3
    $sp = SetupPids
    if (-not $sp -and $p.HasExited) { "setup ended, exit $($p.ExitCode)"; break }
    $ws = @(TopWindows ($sp + $watch))
    if (-not $ws) { continue }
    $text = ($ws | ForEach-Object { Dump $_ }) -join "`n"
    if ($text -eq $seen -and $text -like '*Closing applications*') { $closing++; if ($closing -ge 20 -and -not $acted) { $text += "`n(again)" } else { continue } }
    elseif ($text -eq $seen) { $stuck++; if ($stuck -lt 3) { continue } } else { $stuck = 0 }
    $seen = $text
    Write-Host "--- step $i"
    Shot "wizard-$tag-$i"
    Write-Host $text
    $setupWin = @($ws | Where-Object { $sp -contains $_.Current.ProcessId })
    if (-not $setupWin) { "  (no setup window: waiting)"; continue }
    $w = $setupWin[0]
    if ($text -like '*Closing applications*') {
      if ($closing -ge 20 -and -not $acted) {
        $acted = $true
        "  (setup shows 'Closing applications...' for about a minute: a person looks for the Workbench, finds its question and clicks Save)"
        $q = @($watch | ForEach-Object { TopWindows @($_) } | ForEach-Object { $_.FindAll($TS::Descendants, $TrueCond) } | Where-Object { $_.Current.Name -eq 'Unsaved changes' })
        if ($q) {
          $save = @($q[0].FindAll($TS::Descendants, $TrueCond) | Where-Object { $_.Current.Name -eq 'Save' -and $_.Current.ControlType.ProgrammaticName -eq 'ControlType.Button' })
          if ($save) { $pat = $null; if ($save[0].TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$pat)) { $pat.Invoke(); "  clicked Save in the question at $(Get-Date -Format HH:mm:ss)" } } else { "  (no Save button found)" }
        }
        else { "  (no question window found)" }
      }
      continue
    }
    if ($text -like '*Extracting files*' -or $text -like '*Please wait while Setup*') { continue }
    if ($text -like '*I accept the agreement*') { Keys $w '%a'; Start-Sleep 1 }
    Keys $w '{ENTER}'
  }
  if (-not $p.HasExited) { "setup still running after the walk: stopped"; Stop-Process -Id $p.Id -Force; Get-Process | Where-Object { $_.ProcessName -like '*setup*' } | Stop-Process -Force }
  Select-String -Path "$env:RUNNER_TEMP\wizard-$tag.log" -Pattern 'install mode:|RestartManager|Shutting|Restart|reboot|in use|Error|Failed|Will append' | Select-Object -First 30 | ForEach-Object { "  log: " + $_.Line }
}

function StartDirty($app) {
  Say "a Workbench with an edit that is not saved, holding a file of the $VOld install"
  $env:QT_QPA_PLATFORM = $null
  if ($script:ProbeFromSource) { python -m pip install --quiet -c (Join-Path $Src 'packaging\constraints.txt') -e "$Src[gui]" 2>&1 | Select-Object -Last 5 | ForEach-Object { Write-Host "pip: $_" } }
  else { python -m pip install --quiet -c (Join-Path $Src '.github\r240\constraints-6.40.1.txt') "$(Join-Path $Old "harness_design_studio-$VOld-py3-none-any.whl")[gui]" 2>&1 | Select-Object -Last 5 | ForEach-Object { Write-Host "pip: $_" } }
  python -m pip list 2>$null | Select-String -Pattern 'PySide6|harness' | ForEach-Object { Write-Host "probe package: $_" }

  $dll = Join-Path $app 'graphviz\bin\cdt.dll'
  $script:H0 = (Get-FileHash (Join-Path $Work 'power_lead.yml')).Hash
  $marker = Join-Path $env:RUNNER_TEMP 'dirty.pid'; $plog = Join-Path $env:RUNNER_TEMP 'dirty.log'
  Remove-Item $marker -ErrorAction SilentlyContinue
  $env:Path = (Join-Path $app 'graphviz\bin') + ';' + $env:Path
  $proc = Start-Process -FilePath python -ArgumentList "`"$Src\.github\r240\dirty_probe.py`"", "`"$Work\power_lead.yml`"", "`"$plog`"", "`"$marker`"", "`"$dll`"" -PassThru -RedirectStandardError (Join-Path $env:RUNNER_TEMP 'dirty.err')
  for ($i = 0; $i -lt 60 -and -not (Test-Path $marker); $i++) { Start-Sleep 2 }
  if (-not (Test-Path $marker)) { Get-Content $plog -ErrorAction SilentlyContinue; Get-Content (Join-Path $env:RUNNER_TEMP 'dirty.err') | Select-Object -Last 30; Bad "the probe Workbench did not start"; return $null }
  Start-Sleep 2
  Get-Content $plog
  Shot "dirty-before"
  return $proc
}
function AfterDirty($proc, $app, $tag) {
  Start-Sleep 10
  Say "what happened to the Workbench with the edit that was not saved ($tag)"
  Get-Content (Join-Path $env:RUNNER_TEMP 'dirty.log')
  if ($proc.HasExited) { Write-Host "the Workbench process ended, exit $($proc.ExitCode)" } else { Write-Host "the Workbench process still runs"; Shot "dirty-after-$tag"; (TopWindows @($proc.Id)) | ForEach-Object { Dump $_ } }
  $auto = Join-Path $Work 'power_lead.yml.autosave'
  if (Test-Path $auto) { Write-Host "autosave copy next to the file: yes ($((Get-Item $auto).Length) bytes)" } else { Write-Host "autosave copy next to the file: no" }
  if ((Get-FileHash (Join-Path $Work 'power_lead.yml')).Hash -ne $script:H0) { Write-Host "the harness file holds the edit (saved)" } else { Write-Host "the harness file does not hold the edit" }
  $e = @(Entries); Write-Host "uninstall entry version: $(($e | ForEach-Object { $_.Version }) -join ', ')"
  CheckFolder $app
  $v = (& (Join-Path $app 'bin\harness-design-studio.cmd') --version 2>&1) | Select-Object -Last 1
  Write-Host "installed command: $v"
  if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force }
}

# ---- the scenarios ---------------------------------------------------------------------------------
$UserApp = Join-Path $env:LOCALAPPDATA 'Programs\Harness Design Studio'
switch ($Scenario) {
  'user' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    State "$VOld for this user"
    $app = (Entries)[0].Location.TrimEnd('\'); Write-Host "installed at $app"
    Seed $app
    Shot 'user-before'
    Setup $SetupNew @() 'new' | Out-Null
    State "$VNew over it (no mode, no folder given)"
    $e = @(Entries)
    if ($e.Count -ne 1) { Bad "$($e.Count) uninstall entries after the update (one expected)" } elseif ($e[0].Version -ne $VNew) { Bad "the uninstall entry says $($e[0].Version)" } else { Ok "one uninstall entry, version $VNew" }
    if ($e -and $e[0].Location.TrimEnd('\') -ne $app) { Bad "$VNew went to $($e[0].Location), not to the folder of $VOld ($app)" }
    $pe = @(PathEntries); if ($pe.Count -ne 1) { Bad "$($pe.Count) PATH entries after the update (one expected)" } else { Ok "one PATH entry" }
    CheckFolder $app
    After $app
    FrozenCheck $app 'user'
    Uninstall $app
  }
  'machine' {
    Setup $SetupOld @('/ALLUSERS') 'old' | Out-Null
    State "$VOld for all users"
    $app = (Entries)[0].Location.TrimEnd('\')
    Seed $app
    Setup $SetupNew @() 'new' | Out-Null
    State "$VNew over it (no mode given)"
    $e = @(Entries)
    if ($e.Count -ne 1) { Bad "$VOld for all users, then the $VNew setup with no mode: $($e.Count) installs ($(($e | ForEach-Object { "$($_.Hive) $($_.Version) $($_.Location)" }) -join '; '))" } else { Ok "one install, $($e[0].Hive) $($e[0].Version) at $($e[0].Location)" }
    $ne = ($e | Where-Object { $_.Version -eq $VNew } | Select-Object -First 1)
    if ($ne -and $ne.Location.TrimEnd('\') -eq $app) { CheckFolder $app; After $app; Uninstall $app } else { After $app; $v = NewTerminal }
  }
  'customdir' {
    $app = 'C:\Tools\HDS'
    Setup $SetupOld @('/CURRENTUSER', "/DIR=$app") 'old' | Out-Null
    Seed $app
    Setup $SetupNew @() 'new' | Out-Null
    State "$VNew over a $VOld in $app (no folder given)"
    $e = @(Entries)
    if ($e.Count -eq 1 -and $e[0].Location.TrimEnd('\') -eq $app -and $e[0].Version -eq $VNew) { Ok "the update went to $app" } else { Bad "the update of a $VOld in $app went elsewhere: $(($e | ForEach-Object { "$($_.Version) $($_.Location)" }) -join '; ')" }
    CheckFolder $app
    After $app
    Uninstall $app
  }
  'running' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    $app = (Entries)[0].Location.TrimEnd('\')
    Say "start the $VOld Workbench with a harness open, then run the $VNew setup silently"
    $g = Start-Process -FilePath (Join-Path $app 'harness-design-studio-gui.exe') -ArgumentList "`"$(Join-Path $Work 'power_lead.yml')`"" -PassThru
    Start-Sleep 20
    Shot 'running-before'
    $rc = Setup $SetupNew @() 'new'
    Start-Sleep 3
    if ($g.HasExited) { Write-Host "the $VOld Workbench was closed by the setup (exit $($g.ExitCode))" } else { Write-Host "the $VOld Workbench still runs" }
    Start-Sleep 10
    $again = @(Get-Process -Name 'harness-design-studio-gui' -ErrorAction SilentlyContinue)
    if ($again) { $again | ForEach-Object { Write-Host "running after the setup: pid $($_.Id) $($_.Path) started $($_.StartTime)" } } else { Write-Host "no Workbench runs after the setup (the setup said it would restart the applications)" }
    Shot 'running-after'
    State 'after the setup'
    if ($rc -ne 0) { Bad "the $VNew setup over a running $VOld Workbench ended with exit code $rc" }
    if (-not $g.HasExited) { Stop-Process -Id $g.Id -Force; Start-Sleep 2 }
    CheckFolder $app
    $v = (& (Join-Path $app 'bin\harness-design-studio.cmd') --version 2>&1) | Select-Object -Last 1
    if ("$v" -like "*$VNew*") { Ok "after the update over a running Workbench the command says $VNew" } else { Bad "after the update over a running Workbench the command says '$v'" }
    FrozenCheck $app 'running'
  }
  'mix' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    $rc = Setup $SetupNew @('/ALLUSERS') 'new'
    State "$VOld for this user, then the $VNew setup for all users"
    $e = @(Entries)
    if ($rc -eq 7 -and $e.Count -eq 1 -and $e[0].Version -eq $VOld) { Ok "the $VNew setup for all users stopped (exit 7) and left the $VOld install for this user as it was" }
    else { Bad "a $VOld install for this user and a $VNew setup for all users: exit $rc, $($e.Count) installs: $(($e | ForEach-Object { "$($_.Hive) $($_.Version) $($_.Location)" }) -join '; ')" }
    Select-String -Path (Join-Path $env:RUNNER_TEMP 'setup-new.log') -Pattern 'Stopped' | ForEach-Object { Write-Host "  what the setup says: $($_.Line)" }
    $v = NewTerminal
  }
  'mixrev' {
    Setup $SetupOld @('/ALLUSERS') 'old' | Out-Null
    $rc = Setup $SetupNew @('/CURRENTUSER') 'new'
    State "$VOld for all users, then the $VNew setup for this user"
    $e = @(Entries)
    if ($rc -eq 7 -and $e.Count -eq 1 -and $e[0].Version -eq $VOld) { Ok "the $VNew setup for this user stopped (exit 7) and left the $VOld install for all users" }
    else { Bad "a $VOld install for all users and a $VNew setup for this user: exit $rc, $($e.Count) installs: $(($e | ForEach-Object { "$($_.Hive) $($_.Version) $($_.Location)" }) -join '; ')" }
    Select-String -Path (Join-Path $env:RUNNER_TEMP 'setup-new.log') -Pattern 'Stopped' | ForEach-Object { Write-Host "  what the setup says: $($_.Line)" }
  }
  'zip' {
    $base = 'C:\Tools'
    New-Item -ItemType Directory -Force $base | Out-Null
    Expand-Archive -Path (Join-Path $Old "harness-design-studio-$VOld-windows-x86_64.zip") -DestinationPath $base -Force
    $oldApp = Join-Path $base "harness-design-studio-$VOld"
    Write-Host "unpacked: $((Get-ChildItem $base | ForEach-Object { $_.Name }) -join ', ')"
    $u = [Environment]::GetEnvironmentVariable('Path', 'User'); [Environment]::SetEnvironmentVariable('Path', "$u;$oldApp\bin", 'User')
    Write-Host "bin of $VOld added to the PATH of the user, as INSTALL.txt says"
    Seed $oldApp
    Expand-Archive -Path (Join-Path $New "harness-design-studio-$VNew-windows-x86_64.zip") -DestinationPath $base -Force
    Write-Host "after unpacking ${VNew}: $((Get-ChildItem $base | ForEach-Object { $_.Name }) -join ', ')"
    $newApp = Join-Path $base "harness-design-studio-$VNew"
    After $newApp
    FrozenCheck $newApp 'zip'
  }
  'wizard' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    $app = (Entries)[0].Location.TrimEnd('\')
    $g = Start-Process -FilePath (Join-Path $app 'harness-design-studio-gui.exe') -ArgumentList "`"$(Join-Path $Work 'power_lead.yml')`"" -PassThru
    Start-Sleep 20
    Wizard $SetupNew 'over-running' @($g.Id)
    if ($g.HasExited) { Write-Host "the $VOld Workbench was closed (exit $($g.ExitCode))" } else { Write-Host "the $VOld Workbench still runs"; Stop-Process -Id $g.Id -Force }
    State 'after the wizard'
    Say 'the uninstall wizard'
    $u = Start-Process -FilePath (Join-Path $app 'unins000.exe') -PassThru
    for ($i = 1; $i -le 5; $i++) {
      Start-Sleep 4
      $ws = @(TopWindows (SetupPids))
      if (-not $ws) { if ($u.HasExited) { break } else { continue } }
      Shot "uninstall-$i"; Dump $ws[0]; Keys $ws[0] '{ENTER}'
    }
    State 'after the uninstall wizard'
  }
  'dirty' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    $app = (Entries)[0].Location.TrimEnd('\')
    $proc = StartDirty $app
    if ($proc) {
      $rc = Setup $SetupNew @() 'new'
      if ($rc -ne 0) { Write-Host "the silent setup ended with exit code $rc" }
      AfterDirty $proc $app 'silent'
    }
  }
  'dirtyfrozen' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    $app = (Entries)[0].Location.TrimEnd('\')
    Say "the real $VOld Workbench (frozen) with an edit that is not saved (Ctrl+J adds a splice)"
    $script:H0 = (Get-FileHash (Join-Path $Work 'power_lead.yml')).Hash
    $g = Start-Process -FilePath (Join-Path $app 'harness-design-studio-gui.exe') -ArgumentList "`"$(Join-Path $Work 'power_lead.yml')`"" -PassThru
    Start-Sleep 25
    $w = @(TopWindows @($g.Id))
    if ($w) { $w | ForEach-Object { "before: window '$($_.Current.Name)'" }; Keys $w[0] '^j'; Start-Sleep 3 }
    $w = @(TopWindows @($g.Id)); $w | ForEach-Object { "after Ctrl+J: window '$($_.Current.Name)'" }
    Shot 'dirtyfrozen-before'
    if (-not ($w | Where-Object { $_.Current.Name -like '*`**' })) { Bad "the frozen Workbench shows no unsaved edit after Ctrl+J (walk not valid)" }
    $rc = Setup $SetupNew @() 'new'
    Write-Host "the silent setup ended with exit code $rc"
    Start-Sleep 8
    if ($g.HasExited) { Write-Host "the $VOld Workbench ended, exit $($g.ExitCode)" } else { Write-Host "the $VOld Workbench still runs"; Shot 'dirtyfrozen-after'; (TopWindows @($g.Id)) | ForEach-Object { Dump $_ } | Select-Object -First 8 }
    $auto = Join-Path $Work 'power_lead.yml.autosave'
    Write-Host "autosave copy next to the file: $(Test-Path $auto)"
    if ((Get-FileHash (Join-Path $Work 'power_lead.yml')).Hash -ne $script:H0) { Write-Host "the harness file holds the edit (saved)" } else { Write-Host "the harness file does not hold the edit" }
    Write-Host "uninstall entry version: $((@(Entries) | ForEach-Object { $_.Version }) -join ', ')"
    if (-not $g.HasExited) { Stop-Process -Id $g.Id -Force }
  }
  'dirtysrc' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    $app = (Entries)[0].Location.TrimEnd('\')
    $script:ProbeFromSource = $true
    $proc = StartDirty $app
    if ($proc) {
      $rc = Setup $SetupNew @() 'new'
      if ($rc -ne 0) { Write-Host "the silent setup ended with exit code $rc" }
      AfterDirty $proc $app 'silent, probe from the source checkout (6.41.0), as R206 ran it'
    }
  }
  'dirtyold' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    $app = (Entries)[0].Location.TrimEnd('\')
    $proc = StartDirty $app
    if ($proc) {
      Write-Host "wait 80 s: the Workbench writes its autosave copy one minute after the edit"
      Start-Sleep 80
      Write-Host "autosave copy before the setup: $(Test-Path (Join-Path $Work 'power_lead.yml.autosave'))"
      $rc = Setup $SetupNew @() 'new'
      AfterDirty $proc $app 'silent, edit older than a minute'
    }
  }
  'dirtywizard' {
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    $app = (Entries)[0].Location.TrimEnd('\')
    $proc = StartDirty $app
    if ($proc) {
      Wizard $SetupNew 'dirty' @($proc.Id)
      AfterDirty $proc $app 'wizard'
    }
  }
  'back' {
    Setup $SetupNew @('/CURRENTUSER') 'new' | Out-Null
    $app = (Entries)[0].Location.TrimEnd('\')
    Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
    State "$VOld setup over $VNew (a step back)"
    $v = (& (Join-Path $app 'bin\harness-design-studio.cmd') --version 2>&1) | Select-Object -Last 1
    Write-Host "the command now says: $v"
  }
}
Say "R240 ${Scenario}: $script:Fails finding(s)"
exit 0
