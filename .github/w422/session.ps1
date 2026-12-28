# THROWAWAY (R252 of ROADMAP-6.51, thread "Test HDS 6.42.2 as installed"). Never merged.
# 1. the PUBLISHED 6.42.2 setup over the PUBLISHED 6.42.1 setup (silent, per user), release_check;
# 2. WIN42-06 with a real silent setup: a 6.42.2 Workbench with an unsaved edit, the 6.42.2 setup
#    /VERYSILENT over it. Rounds: nobody answers until the setup has given up, then Cancel,
#    Discard or Save; and Save at once while the setup still waits. For each: the question's
#    words, the setup's exit code and time, the autosave copy, the file, the status line 4 s and
#    13 s after the answer, the install after the setup (rollback).
# Lines W422-OK / W422-FINDING / W422-NOTE in the log. Windows PowerShell 5.1 (UI Automation).
param([string]$Old, [string]$New, [string]$Src, [string]$Mode = 'full')
$ErrorActionPreference = 'Continue'
$VOld = '6.42.1'; $VNew = '6.42.2'
$SetupOld = Join-Path $Old "harness-design-studio-$VOld-windows-x86_64-setup.exe"
$SetupNew = Join-Path $New "harness-design-studio-$VNew-windows-x86_64-setup.exe"
$Work = Join-Path $env:RUNNER_TEMP 'work'
$Settings = Join-Path $env:APPDATA 'harness-design-studio'
$script:Fails = 0
$Py = (Get-Command python).Source
New-Item -ItemType Directory -Force $Work | Out-Null
Copy-Item -Recurse -Force (Join-Path $Src 'src\hds\examples\*') $Work

function Say($t) { Write-Host ""; Write-Host ("=== {0:HH:mm:ss.fff} {1}" -f (Get-Date).ToUniversalTime(), $t) }
function Ok($t) { Write-Host "W422-OK: $t" }
function Bad($t) { Write-Host "W422-FINDING: $t"; Write-Host "::warning::$t"; $script:Fails++ }
function Note($t) { Write-Host "W422-NOTE: $t" }
function Stamp { "{0:HH:mm:ss.fff}" -f (Get-Date).ToUniversalTime() }

function SetupLog($log) {
  if (Test-Path $log) {
    Select-String -Path $log -Pattern 'install mode:|RestartManager|Restart Manager|Shutting|Closing|in use|Error|Failed|Rolling back|Rolled back|Exit code|Uninstall|Deinitializing|Log closed|aborted|Stopped' |
      Select-Object -First 40 | ForEach-Object { Write-Host ("  log: " + $_.Line) }
  }
}
function Setup($exe, [string[]]$extra, $tag) {
  $log = Join-Path $env:RUNNER_TEMP "setup-$tag.log"
  $a = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$log") + $extra
  $t = Get-Date
  $p = Start-Process -FilePath $exe -ArgumentList $a -Wait -PassThru
  Write-Host ("setup {0} {1}: exit {2} in {3:n1} s" -f $tag, ($extra -join ' '), $p.ExitCode, ((Get-Date) - $t).TotalSeconds)
  SetupLog $log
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
function TreeOf($dir) {
  if (-not (Test-Path $dir)) { return @() }
  $base = (Resolve-Path $dir).Path.TrimEnd('\') + '\'
  Get-ChildItem -Recurse -Force $dir | ForEach-Object { $_.FullName.Substring($base.Length) } | Sort-Object
}
function ZipTree {
  $zip = Join-Path $New "harness-design-studio-$VNew-windows-x86_64.zip"
  $code = "import zipfile,sys`nz=zipfile.ZipFile(sys.argv[1])`ns=set()`nfor n in z.namelist():`n  p=n.split('/',1)[1].rstrip('/') if '/' in n else ''`n  parts=p.split('/')`n  for i in range(1,len(parts)+1):`n    q='\\'.join(parts[:i])`n    q and s.add(q)`nprint('\n'.join(sorted(s)))"
  $f = Join-Path $env:RUNNER_TEMP 'ziptree.py'; Set-Content -Path $f -Value $code -Encoding ascii
  & $Py $f $zip
}
$script:Want = $null
function CheckFolder($app, $tag) {
  if ($null -eq $script:Want) { $script:Want = ZipTree }
  $have = TreeOf $app
  $cmp = Compare-Object -ReferenceObject $script:Want -DifferenceObject $have
  $extra = $cmp | Where-Object { $_.SideIndicator -eq '=>' } | ForEach-Object { $_.InputObject } | Where-Object { $_ -notlike 'unins000.*' }
  $missing = $cmp | Where-Object { $_.SideIndicator -eq '<=' } | ForEach-Object { $_.InputObject }
  Write-Host "program folder ${tag}: $($have.Count) entries (the $VNew zip: $($script:Want.Count))"
  if ($extra) { $extra | Select-Object -First 20 | ForEach-Object { "  not in $VNew : $_" }; Bad "${tag}: $($extra.Count) entries in $app that the $VNew zip does not have" } else { Ok "${tag}: nothing in $app that $VNew does not have" }
  if ($missing) { $missing | Select-Object -First 20 | ForEach-Object { "  missing: $_" }; Bad "${tag}: $($missing.Count) files of $VNew missing in $app" } else { Ok "${tag}: every file of $VNew is in $app" }
}

# ---- UI Automation -----------------------------------------------------------------------------
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$UIA = [System.Windows.Automation.AutomationElement]
$TS = [System.Windows.Automation.TreeScope]
$TrueCond = [System.Windows.Automation.Condition]::TrueCondition
function TopWindows([int]$procId) { @($UIA::RootElement.FindAll($TS::Children, $TrueCond) | Where-Object { $_.Current.ProcessId -eq $procId }) }
function Texts([int]$procId) {
  foreach ($w in (TopWindows $procId)) {
    "window: '$($w.Current.Name)' class $($w.Current.ClassName)"
    $w.FindAll($TS::Descendants, $TrueCond) | ForEach-Object {
      $c = $_.Current
      if ($c.Name -and -not $c.IsOffscreen) { "  [$($c.ControlType.ProgrammaticName -replace 'ControlType.','')] $($c.Name)" }
    } | Select-Object -First 80
  }
}
function StatusLine([int]$procId) {
  foreach ($w in (TopWindows $procId)) {
    $w.FindAll($TS::Descendants, $TrueCond) | Where-Object { $_.Current.ControlType.ProgrammaticName -eq 'ControlType.StatusBar' } | ForEach-Object { $_.Current.Name }
  }
}
function QuestionWindow([int]$procId) {
  foreach ($w in (TopWindows $procId)) {
    $t = ($w.FindAll($TS::Descendants, $TrueCond) | ForEach-Object { $_.Current.Name }) -join "`n"
    if ($t -like '*asked to close*' -or $t -like '*wants to close*') { return $w }
  }
  return $null
}
function Press($w, [string[]]$names) {
  $btns = @($w.FindAll($TS::Descendants, $TrueCond) | Where-Object { $_.Current.ControlType.ProgrammaticName -eq 'ControlType.Button' })
  Write-Host ("  buttons: " + (($btns | ForEach-Object { "'" + $_.Current.Name + "'" }) -join ', '))
  foreach ($n in $names) {
    $b = $btns | Where-Object { ($_.Current.Name -replace '&', '') -eq $n } | Select-Object -First 1
    if ($b) {
      $ip = $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
      Write-Host "  $(Stamp) invoke '$($b.Current.Name)'"
      $ip.Invoke()
      return $true
    }
  }
  Write-Host "  no button named $($names -join ' / ')"
  return $false
}
$Wsh = New-Object -ComObject WScript.Shell
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class K { [DllImport("user32.dll")] public static extern void keybd_event(byte v, byte s, uint f, UIntPtr e);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h); }
"@
function CtrlJ($w) {
  [K]::keybd_event(0x12, 0, 0, [UIntPtr]::Zero); [K]::keybd_event(0x12, 0, 2, [UIntPtr]::Zero)
  [K]::SetForegroundWindow([IntPtr]$w.Current.NativeWindowHandle) | Out-Null
  Start-Sleep -Milliseconds 500
  [K]::keybd_event(0x11, 0, 0, [UIntPtr]::Zero); [K]::keybd_event(0x4A, 0, 0, [UIntPtr]::Zero)
  [K]::keybd_event(0x4A, 0, 2, [UIntPtr]::Zero); [K]::keybd_event(0x11, 0, 2, [UIntPtr]::Zero)
}

# ---- 1. 6.42.2 over 6.42.1 --------------------------------------------------------------------------
Say "install $VOld for this user (silent)"
Setup $SetupOld @('/CURRENTUSER') 'old' | Out-Null
$app = (Entries)[0].Location.TrimEnd('\'); Write-Host "installed at $app"
$gui = Join-Path $app 'harness-design-studio-gui.exe'
$cli = Join-Path $app 'bin\harness-design-studio.cmd'
Write-Host "the installed command: $((& $cli --version 2>&1) | Select-Object -Last 1)"
Say "install $VNew over it (silent, no mode given)"
$rc = Setup $SetupNew @() 'new'
if ($rc -ne 0) { Bad "the $VNew setup over $VOld ended with exit code $rc" }
$e = @(Entries)
if ($e.Count -ne 1 -or $e[0].Version -ne $VNew) { Bad "uninstall entries after the update: $(($e | ForEach-Object { $_.Version }) -join ', ')" } else { Ok "one uninstall entry, version $VNew" }
CheckFolder $app "after $VNew over $VOld"
$v = (& $cli --version 2>&1) | Select-Object -Last 1
if ("$v" -like "*$VNew*") { Ok "the installed command says $VNew" } else { Bad "the installed command says '$v'" }
if ($Mode -eq 'full') {
$env:QT_QPA_PLATFORM = 'offscreen'
$rcl = Join-Path $env:RUNNER_TEMP 'rc-upgrade.log'
& $Py (Join-Path $Src 'tools\release_check.py') --frozen --version $VNew --work (Join-Path $env:RUNNER_TEMP 'w-rc') --hds $cli --wireviz (Join-Path $app 'bin\wireviz.cmd') *> $rcl
$rcc = $LASTEXITCODE
Remove-Item Env:QT_QPA_PLATFORM
if ($rcc -eq 0) { Ok "release_check --frozen: $((Get-Content $rcl)[-1])" } else { Get-Content $rcl | Select-Object -Last 30; Bad "release_check --frozen fails on the updated install" }
}
function Files($t) {
  Write-Host "-- files ${t}:"
  Get-ChildItem -Force $Work -Filter 'power_lead*' | ForEach-Object { "   work: $($_.Name) $($_.Length) $($_.LastWriteTime.ToString('HH:mm:ss'))" }
  Get-ChildItem -Force $Work -Filter '*.lock' -ErrorAction SilentlyContinue | ForEach-Object { "   lock: $($_.Name): $((Get-Content $_.FullName) -join ' ')" }
  Get-ChildItem -Force $Work -Filter '.*' -ErrorAction SilentlyContinue | ForEach-Object { "   dot-file: $($_.Name) $($_.Length)" }
  Get-ChildItem -Recurse -Force (Join-Path $Settings 'unsaved') -ErrorAction SilentlyContinue | ForEach-Object { "   unsaved: $($_.Name) $($_.Length)" }
  if (Test-Path (Join-Path $Settings 'Workbench.ini')) { Get-Content (Join-Path $Settings 'Workbench.ini') | Select-String -Pattern 'dropped|untitled|session|recent' | ForEach-Object { "   ini: $_" } }
}

# ---- 2. WIN42-06: the silent setup over a Workbench with an unsaved edit ---------------------------
function Round($answer, [switch]$AtOnce) {
  $tag = if ($AtOnce) { "$answer at once" } else { "no answer, then $answer" }
  Say "session end round: $tag"
  $f = Join-Path $Work 'power_lead.yml'
  Copy-Item -Force (Join-Path $Src 'src\hds\examples\power_lead.yml') $f
  Copy-Item -Force (Join-Path $Src 'src\hds\examples\power_lead.meta.yaml') (Join-Path $Work 'power_lead.meta.yaml')
  Remove-Item -Force "$f.autosave", "$f.bak", (Join-Path $Work 'power_lead.meta.yaml.autosave'), (Join-Path $Work 'power_lead.meta.yaml.bak') -ErrorAction SilentlyContinue
  $h0 = (Get-FileHash $f).Hash
  Files "before the round"
  $g = Start-Process -FilePath $gui -ArgumentList "`"$f`"" -PassThru
  Start-Sleep 25
  Write-Host "-- 25 s after the start:"; Texts $g.Id | Select-Object -First 25
  $w = @(TopWindows $g.Id)
  if (-not $w) { Bad "${tag}: no Workbench window"; return }
  $null = $Wsh.AppActivate([int]$g.Id); Start-Sleep -Milliseconds 400
  try { $w[0].SetFocus() } catch {}
  $Wsh.SendKeys('^j'); Start-Sleep 3
  $title = (TopWindows $g.Id | ForEach-Object { $_.Current.Name }) -join ' | '
  if ($title -notlike '*`**') { Write-Host "  (SendKeys gave no edit; keybd_event)"; CtrlJ $w[0]; Start-Sleep 3; $title = (TopWindows $g.Id | ForEach-Object { $_.Current.Name }) -join ' | ' }
  Write-Host "after Ctrl+J: $title"
  if ($title -notlike '*`**') { Bad "${tag}: no unsaved edit after Ctrl+J (round not valid)"; Stop-Process -Id $g.Id -Force; return }
  $log = Join-Path $env:RUNNER_TEMP ("setup-round-" + ($answer + $(if ($AtOnce) { '-now' } else { '' })) + ".log")
  $t0 = Get-Date
  Write-Host "$(Stamp) setup /VERYSILENT starts"
  $sp = Start-Process -FilePath $SetupNew -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/LOG=$log") -PassThru
  $q = $null; $qAt = $null
  while (((Get-Date) - $t0).TotalSeconds -lt 90) {
    if (-not $q) { $q = QuestionWindow $g.Id; if ($q) { $qAt = ((Get-Date) - $t0).TotalSeconds; Write-Host ("$(Stamp) question shown {0:n1} s after the setup started" -f $qAt) } }
    if ($q -and $AtOnce) { break }
    if ($sp.HasExited) { break }
    if ($g.HasExited) { break }
    Start-Sleep -Milliseconds 200
  }
  if ($q) {
    $txt = (Texts $g.Id) -join "`n"; Write-Host $txt
    if ($txt -like '*Windows or a setup asked to close Harness Design Studio.*') { Ok "${tag}: the question starts 'Windows or a setup asked to close Harness Design Studio.'" } else { Bad "${tag}: the question does not start with the 6.42.2 words" }
    if ($AtOnce) { Start-Sleep -Milliseconds 800 }
    if (Test-Path "$f.autosave") { Ok "${tag}: autosave copy written before the answer ($((Get-Item "$f.autosave").Length) bytes)" } else { Bad "${tag}: no autosave copy next to the file while the question stands" }
  } else { Bad "${tag}: no session end question within 90 s"; Texts $g.Id }
  if ($AtOnce -and $q) {
    Start-Sleep -Milliseconds 300
    $null = Press $q @($answer)
    $ta = Get-Date
    $sp.WaitForExit(120000) | Out-Null
  } else {
    $sp.WaitForExit(120000) | Out-Null
    Write-Host ("$(Stamp) setup ended, exit {0} after {1:n1} s; Workbench running: {2}" -f $sp.ExitCode, ((Get-Date) - $t0).TotalSeconds, (-not $g.HasExited))
    Start-Sleep 3
    if ($g.HasExited) { Bad "${tag}: the Workbench ended (exit $($g.ExitCode)) without an answer" }
    $q = QuestionWindow $g.Id
    if ($q) { Ok "${tag}: the question still stands after the setup ended" ; $names = switch ($answer) { 'Save' { @('Save') } 'Discard' { @('Discard', "Don't Save", 'Close without Saving') } default { @('Cancel') } }; $null = Press $q $names } else { Bad "${tag}: no question after the setup ended" }
    $ta = Get-Date
  }
  Write-Host ("setup exit code {0}, {1:n1} s in all" -f $sp.ExitCode, ($sp.ExitTime - $sp.StartTime).TotalSeconds)
  SetupLog $log
  Start-Sleep 4
  $alive = -not $g.HasExited
  Write-Host "$(Stamp) 4 s after the answer: Workbench running $alive; status line: '$(if ($alive) { StatusLine $g.Id })'"
  Start-Sleep 9
  $alive = -not $g.HasExited
  $st = if ($alive) { (StatusLine $g.Id) -join ' ' } else { '' }
  Write-Host "$(Stamp) 13 s after the answer: Workbench running $alive; status line: '$st'"
  if ($alive) { $title = (TopWindows $g.Id | ForEach-Object { $_.Current.Name }) -join ' | '; Write-Host "  title: $title"; Texts $g.Id | Select-Object -First 30 }
  $gone = $st -like '*was not closed after all*'
  if ($answer -eq 'Cancel') {
    if ($gone) { Bad "${tag}: the status line says 'not closed after all' after Cancel" } elseif ($alive) { Ok "${tag}: Cancel: the Workbench runs on, no 'not closed' line" }
    if (Test-Path "$f.autosave") { Note "${tag}: the autosave copy is still there after Cancel" } else { Note "${tag}: no autosave copy after Cancel" }
  } elseif ($alive) {
    if ($gone) { Ok "${tag}: status line 10 s after the answer: '$st'" } else { Bad "${tag}: no 'not closed after all' status line 13 s after the answer" }
  } else { Note "${tag}: the Workbench closed after the answer (exit $($g.ExitCode))" }
  $saved = (Get-FileHash $f).Hash -ne $h0
  $auto = Test-Path "$f.autosave"
  Write-Host "file holds the edit: $saved; autosave copy: $auto"
  if ($answer -eq 'Save' -and -not $saved) { Bad "${tag}: Save did not write the file" }
  if ($answer -ne 'Save' -and $saved) { Bad "${tag}: the file was written after $answer" }
  if ($answer -ne 'Cancel' -and $auto) { Bad "${tag}: the autosave copy is still there after $answer" }
  $e = @(Entries); Write-Host "uninstall entries now: $(($e | ForEach-Object { $_.Version }) -join ', ')"
  if ($e.Count -ne 1 -or $e[0].Version -ne $VNew) { Bad "${tag}: uninstall entries after the round: $(($e | ForEach-Object { $_.Version }) -join ', ')" }
  if (-not $g.HasExited) { Stop-Process -Id $g.Id -Force; Start-Sleep 2 }
  Remove-Item -Force "$f.autosave" -ErrorAction SilentlyContinue
  CheckFolder $app "after round '$tag'"
  $v = (& $cli --version 2>&1) | Select-Object -Last 1
  if ("$v" -like "*$VNew*") { Ok "${tag}: the installed command still runs and says $VNew" } else { Bad "${tag}: the installed command says '$v' after the round" }
}
if ($Mode -eq 'r3') {
  Round 'Save' -AtOnce
  Round 'Discard' -AtOnce
  Round 'Cancel' -AtOnce
} elseif ($Mode -eq 'full') {
  Round 'Cancel'
  Round 'Discard'
  Round 'Save'
  Round 'Save' -AtOnce
} else {
  Round 'Save'
  Say "start with the file again after the Save round (run 1: the next Workbench showed Untitled)"
  Files "after the Save round"
  $f = Join-Path $Work 'power_lead.yml'
  Copy-Item -Force (Join-Path $Src 'src\hds\examples\power_lead.yml') $f
  $g = Start-Process -FilePath $gui -ArgumentList "`"$f`"" -PassThru
  foreach ($t in 3, 8, 15, 25) { Start-Sleep -Seconds ($(if ($t -eq 3) { 3 } elseif ($t -eq 8) { 5 } elseif ($t -eq 15) { 7 } else { 10 })); Write-Host "-- $t s after the start:"; Texts $g.Id | Select-Object -First 30 }
  if (-not $g.HasExited) { Stop-Process -Id $g.Id -Force; Start-Sleep 2 }
  Files "after the restart"
  Round 'Save' -AtOnce
  Round 'Discard' -AtOnce
}

Say "W422 session walk: $script:Fails findings"
exit 0
