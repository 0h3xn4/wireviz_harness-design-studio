# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# R215: what a hung Graphviz dot does on Windows, for tests/dot_diag.py (CI diagnostics only).
# The quick parts come first: on a busy runner the caller may end this script before its end,
# and keeps what it printed so far.
param([int]$DotPid, [int]$Worker)
$ErrorActionPreference = 'Continue'
'== dot process (Get-Process)'
$p = Get-Process -Id $DotPid -ErrorAction SilentlyContinue
if ($p) {
  $p | Select-Object Id,StartTime,TotalProcessorTime,UserProcessorTime,PrivilegedProcessorTime,
    HandleCount,WorkingSet64 | Format-List | Out-String -Width 300
  '== its threads'
  $p.Threads | Select-Object Id,ThreadState,WaitReason,TotalProcessorTime |
    Format-Table -AutoSize | Out-String -Width 300
  '== its modules (load order)'
  ($p.Modules | ForEach-Object { $_.ModuleName }) -join ' '
} else { 'not running' }
'== font cache services'
Get-Service FontCache* -ErrorAction SilentlyContinue | Select-Object Name,Status |
  Format-Table -AutoSize | Out-String
'== dot, WerFault, python, conhost processes; children of this worker and of dot'
$all = Get-CimInstance Win32_Process -Property ProcessId,ParentProcessId,Name,CreationDate,
  KernelModeTime,UserModeTime,HandleCount,ThreadCount,CommandLine
$all | Where-Object {
  $_.Name -match '^(dot|wer|python|conhost)' -or $_.ParentProcessId -in @($Worker, $DotPid)
} | Select-Object ProcessId,ParentProcessId,Name,CreationDate,KernelModeTime,UserModeTime,
  HandleCount,ThreadCount,CommandLine | Format-List | Out-String -Width 400
'== Application event log, last 20 minutes (crashes, crash reports, hangs)'
$since = (Get-Date).AddMinutes(-20)
Get-WinEvent -MaxEvents 20 -ErrorAction SilentlyContinue -FilterHashtable @{
  LogName = 'Application'; StartTime = $since
  ProviderName = 'Application Error', 'Windows Error Reporting', 'Application Hang'
} | Select-Object TimeCreated,ProviderName,Id,Message | Format-List | Out-String -Width 400
'== WER report queue and crash dumps'
Get-ChildItem 'C:\ProgramData\Microsoft\Windows\WER\ReportQueue',
  'C:\ProgramData\Microsoft\Windows\WER\ReportArchive', "$env:LOCALAPPDATA\CrashDumps" `
  -ErrorAction SilentlyContinue | Select-Object FullName,LastWriteTime |
  Format-Table -AutoSize | Out-String -Width 300
'== fontconfig cache folder'
Get-ChildItem "$env:LOCALAPPDATA\fontconfig" -Recurse -Force -ErrorAction SilentlyContinue |
  Select-Object FullName,Length,LastWriteTime | Format-Table -AutoSize | Out-String -Width 300
'== end'
