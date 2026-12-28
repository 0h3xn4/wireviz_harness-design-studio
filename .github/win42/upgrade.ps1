# THROWAWAY (R246 of ROADMAP-6.50, thread "Test HDS 6.42.0 on Windows"). Never merged.
# Installs the PUBLISHED 6.41.1 setup, uses it (recent files, a team standard, an autosave copy,
# the count cache of a project), runs the PUBLISHED 6.42.0 setup over it and records what the
# user is left with; then the session end question of 6.42.0 when a setup closes a Workbench
# with an unsaved edit (UPG-16 text). Findings only: lines R246-FINDING in the log.
# Windows PowerShell 5.1 (UI Automation). Usage: upgrade.ps1 -Old DIR -New DIR -Src DIR
param([string]$Old, [string]$New, [string]$Src)
$ErrorActionPreference = 'Continue'
$VOld = '6.41.1'; $VNew = '6.42.0'
$SetupOld = Join-Path $Old "harness-design-studio-$VOld-windows-x86_64-setup.exe"
$SetupNew = Join-Path $New "harness-design-studio-$VNew-windows-x86_64-setup.exe"
$Work = Join-Path $env:RUNNER_TEMP 'work'
$Settings = Join-Path $env:APPDATA 'harness-design-studio'
$Local = Join-Path $env:LOCALAPPDATA 'harness-design-studio'
$Ini = Join-Path $Settings 'Workbench.ini'
$script:Fails = 0
$Py = (Get-Command python).Source  # setup-python's; the PATH is reset below for the new-terminal check
Write-Host "python: $Py"
New-Item -ItemType Directory -Force $Work | Out-Null
Copy-Item -Recurse -Force (Join-Path $Src 'src\hds\examples\*') $Work

function Say($t) { Write-Host ""; Write-Host "=== $t" }
function Ok($t) { Write-Host "R246-OK: $t" }
function Bad($t) { Write-Host "R246-FINDING: $t"; Write-Host "::warning::$t"; $script:Fails++ }

function Setup($exe, [string[]]$extra, $tag) {
  $log = Join-Path $env:RUNNER_TEMP "setup-$tag.log"
  $a = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$log") + $extra
  $t = Get-Date
  $p = Start-Process -FilePath $exe -ArgumentList $a -Wait -PassThru
  Write-Host ("setup {0} {1}: exit {2} in {3:n0} s" -f $tag, ($extra -join ' '), $p.ExitCode, ((Get-Date) - $t).TotalSeconds)
  Select-String -Path $log -Pattern 'install mode:|RestartManager|Shutting|Restart|reboot|in use|Error|Failed|Rolling back|Uninstall' |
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
            $out += [pscustomobject]@{ Hive = $hive; Key = $_.PSChildName; Version = $p.DisplayVersion; Location = $p.InstallLocation }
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
  Entries | ForEach-Object { "uninstall entry: $($_.Hive) $($_.Key) version $($_.Version) at $($_.Location)" }
  PathEntries
  Shortcuts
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
  & $Py $f $zip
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
  if ($p.HasExited) { Write-Host "the Workbench stopped by itself, exit $($p.ExitCode)" } else { $p.CloseMainWindow() | Out-Null; Start-Sleep 4; if (-not $p.HasExited) { Write-Host "(closed by force after CloseMainWindow)"; Stop-Process -Id $p.Id -Force } }
}
function Hashes($dir) {
  if (-not (Test-Path $dir)) { return @() }
  Get-ChildItem -Recurse -File $dir | Where-Object { $_.FullName -notlike '*\Programs\*' } | ForEach-Object { "$($_.FullName.Substring($dir.Length)) $($_.Length) $((Get-FileHash $_.FullName).Hash.Substring(0,16))" }
}
function Listing($t, $dir) { Write-Host "-- $t ($dir)"; Hashes $dir | ForEach-Object { "   $_" } }

# ---- UI Automation -----------------------------------------------------------------------------
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$UIA = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]
$TrueCond = [System.Windows.Automation.Condition]::TrueCondition
function TopWindows([int[]]$pids) { $UIA::RootElement.FindAll($TS::Children, $TrueCond) | Where-Object { $pids -contains $_.Current.ProcessId } }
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

# ---- the walk ---------------------------------------------------------------------------------------
Say "install $VOld for this user (silent)"
Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
State "$VOld installed"
$app = (Entries)[0].Location.TrimEnd('\'); Write-Host "installed at $app"
$gui = Join-Path $app 'harness-design-studio-gui.exe'
$cli = Join-Path $app 'bin\harness-design-studio.cmd'

Say "seed with ${VOld}: a harness, the flatsat project (count cache), a team standard, an autosave copy"
Gui $gui (Join-Path $Work 'power_lead.yml') 25
Gui $gui (Join-Path $Work 'flatsat\system.blocks.yaml') 50
if (Test-Path $Ini) { Ok "settings file written by $VOld"; Get-Content $Ini | Select-Object -First 30 } else { Bad "$VOld wrote no settings file $Ini" }
& $cli standard save TEAM --config (Join-Path $Work 'project\config') --version 1 --description 'R246 walk' 2>&1 | ForEach-Object { "  $_" }
New-Item -ItemType Directory -Force (Join-Path $Settings 'unsaved') | Out-Null
Copy-Item (Join-Path $Work 'signal_pair.yml') (Join-Path $Settings 'unsaved\untitled-20261228-060000-1.yml.autosave')
Listing "settings before" $Settings
Listing "local data before (count cache)" $Local
$BeforeS = Hashes $Settings; $BeforeL = Hashes $Local
if (-not ($BeforeL | Where-Object { $_ -like '*cache*' })) { Bad "$VOld wrote no count cache under $Local after opening the flatsat project for 50 s (walk weaker)" }

Say "install $VNew over it (silent, no mode, no folder given)"
$rc = Setup $SetupNew @() 'new'
if ($rc -ne 0) { Bad "the $VNew setup over $VOld ended with exit code $rc" }
State "$VNew over $VOld"
$e = @(Entries)
if ($e.Count -ne 1) { Bad "$($e.Count) uninstall entries after the update (one expected)" } elseif ($e[0].Version -ne $VNew) { Bad "the uninstall entry says $($e[0].Version)" } else { Ok "one uninstall entry, version $VNew" }
if ($e -and $e[0].Location.TrimEnd('\') -ne $app) { Bad "$VNew went to $($e[0].Location), not to the folder of $VOld ($app)" }
$pe = @(PathEntries); if ($pe.Count -ne 1) { Bad "$($pe.Count) PATH entries after the update (one expected)" } else { Ok "one PATH entry" }
CheckFolder $app

Say "user data after the update"
$nowS = Hashes $Settings; $nowL = Hashes $Local
if (Compare-Object $BeforeS $nowS) { Compare-Object $BeforeS $nowS | ForEach-Object { "  $($_.SideIndicator) $($_.InputObject)" }; Bad "the settings folder changed during the update" } else { Ok "settings folder byte-equal after the update ($($nowS.Count) files)" }
if (Compare-Object $BeforeL $nowL) { Compare-Object $BeforeL $nowL | ForEach-Object { "  $($_.SideIndicator) $($_.InputObject)" }; Bad "the local data folder (count cache) changed during the update" } else { Ok "local data folder (count cache) byte-equal after the update ($($nowL.Count) files)" }
$v = (& $cli --version 2>&1) | Select-Object -Last 1
if ("$v" -like "*$VNew*") { Ok "the installed command says $VNew" } else { Bad "the installed command says '$v', not $VNew" }
$l = (& $cli standard list 2>&1) -join "`n"; Write-Host $l
if ($l -like '*TEAM*') { Ok "$VNew lists the team standard saved by $VOld" } else { Bad "$VNew does not list the team standard TEAM of $VOld" }
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$nv = (cmd /c "hds --version 2>&1") | Select-Object -Last 1
if ("$nv" -like "*$VNew*") { Ok "hds in a new terminal is $VNew" } else { Bad "hds in a new terminal runs '$nv', not $VNew" }

Say "$VNew opens the autosave copy question, the recent files and the flatsat project (count cache)"
$g = Start-Process -FilePath $gui -PassThru
Start-Sleep 20
TopWindows @($g.Id) | ForEach-Object { Dump $_ } | Select-Object -First 60
if (-not $g.HasExited) { Stop-Process -Id $g.Id -Force; Start-Sleep 2 }
Gui $gui (Join-Path $Work 'signal_pair.yml') 20
$t = Get-Content -Raw $Ini
if ($t -like '*signal_pair*' -and $t -like '*power_lead*') { Ok "$VNew kept the recent file of $VOld and added its own" } else { Get-Content $Ini; Bad "recent files after ${VNew}: the $VOld entry is gone" }
Gui $gui (Join-Path $Work 'flatsat\system.blocks.yaml') 50
Listing "local data after $VNew opened the flatsat project" $Local
if (Test-Path (Join-Path $Settings 'unsaved\untitled-20261228-060000-1.yml.autosave')) { Ok "the autosave copy of $VOld is still there" } else { Bad "the autosave copy of $VOld is gone after $VNew started" }

Say "session end: a $VNew Workbench with an unsaved edit (Ctrl+J), then the $VNew setup again (silent)"
$h0 = (Get-FileHash (Join-Path $Work 'power_lead.yml')).Hash
$g = Start-Process -FilePath $gui -ArgumentList "`"$(Join-Path $Work 'power_lead.yml')`"" -PassThru
Start-Sleep 25
$w = @(TopWindows @($g.Id))
if ($w) { $w | ForEach-Object { "before: window '$($_.Current.Name)'" }; Keys $w[0] '^j'; Start-Sleep 3 }
$w = @(TopWindows @($g.Id)); $w | ForEach-Object { "after Ctrl+J: window '$($_.Current.Name)'" }
if (-not ($w | Where-Object { $_.Current.Name -like '*`**' })) { Bad "the frozen $VNew Workbench shows no unsaved edit after Ctrl+J (session end walk not valid)" }
$rc = Setup $SetupNew @() 'again'
Write-Host "the silent setup over the Workbench with an unsaved edit ended with exit code $rc"
Start-Sleep 6
if ($g.HasExited) { Write-Host "the Workbench ended, exit $($g.ExitCode)" } else {
  Write-Host "the Workbench still runs; its windows:"
  $dump = (TopWindows @($g.Id)) | ForEach-Object { Dump $_ }
  $dump | Select-Object -First 60
  $txt = $dump -join "`n"
  if ($txt -like '*Windows or a setup wants to close Harness Design Studio*') { Ok "the session end question starts with why it comes (UPG-16 text of $VNew)" } else { Bad "the session end question of $VNew does not say that Windows or a setup wants to close it" }
}
$auto = Join-Path $Work 'power_lead.yml.autosave'
if (Test-Path $auto) { Ok "autosave copy next to the file ($((Get-Item $auto).Length) bytes)" } else { Write-Host "no autosave copy next to the file"; Get-ChildItem (Join-Path $Settings 'unsaved') | ForEach-Object { "  unsaved: $($_.Name)" } }
if ((Get-FileHash (Join-Path $Work 'power_lead.yml')).Hash -ne $h0) { Write-Host "the harness file holds the edit (saved)" } else { Write-Host "the harness file does not hold the edit (not saved by anyone)" }
$e = @(Entries); Write-Host "uninstall entries now: $(($e | ForEach-Object { $_.Version }) -join ', ')"
if (-not $g.HasExited) { Stop-Process -Id $g.Id -Force; Start-Sleep 2 }
CheckFolder $app

Say "release_check --frozen on the updated install"
$env:QT_QPA_PLATFORM = 'offscreen'
$log = Join-Path $env:RUNNER_TEMP "rc-upgrade.log"
& $Py (Join-Path $Src 'tools\release_check.py') --frozen --version $VNew --work (Join-Path $env:RUNNER_TEMP "w-rc") --hds $cli --wireviz (Join-Path $app 'bin\wireviz.cmd') *> $log
$rcc = $LASTEXITCODE
Remove-Item Env:QT_QPA_PLATFORM
if ($rcc -eq 0) { Ok "release_check: $((Get-Content $log)[-1])" } else { Get-Content $log | Select-Object -Last 30; Bad "release_check --frozen fails on the updated install" }

Say "R246 upgrade walk: $script:Fails findings"
Write-Host "R246-APP $app"
exit 0
