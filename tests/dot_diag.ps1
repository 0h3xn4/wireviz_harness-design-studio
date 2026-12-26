# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# R215: what a hung Graphviz dot does on Windows, for tests/dot_diag.py (CI diagnostics only).
param([int]$DotPid, [int]$Worker)
$ErrorActionPreference = 'Continue'
'== dot process (Get-Process)'
$p = Get-Process -Id $dotPid -ErrorAction SilentlyContinue
if ($p) {
  $p | Select-Object Id,StartTime,TotalProcessorTime,UserProcessorTime,PrivilegedProcessorTime,HandleCount,WorkingSet64,Responding | Format-List | Out-String -Width 300
  '== its threads'
  $p.Threads | Select-Object Id,ThreadState,WaitReason,TotalProcessorTime,StartTime | Format-Table -AutoSize | Out-String -Width 300
  '== its modules (load order)'
  ($p.Modules | ForEach-Object { $_.ModuleName }) -join ' '
} else { 'not running' }
'== dot, WerFault, python, conhost processes'
Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(dot|wer|python|conhost|cdb)' } | Select-Object ProcessId,ParentProcessId,Name,CreationDate,KernelModeTime,UserModeTime,HandleCount,ThreadCount,CommandLine | Format-List | Out-String -Width 400
'== children of this worker and of dot'
Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -in @($worker, $dotPid) } | Select-Object ProcessId,ParentProcessId,Name,CreationDate,CommandLine | Format-List | Out-String -Width 400
'== Application event log, last 20 minutes (errors, crash reports, hangs)'
Get-WinEvent -FilterHashtable @{LogName='Application'; StartTime=(Get-Date).AddMinutes(-20)} -ErrorAction SilentlyContinue | Where-Object { $_.ProviderName -match 'Application Error|Windows Error Reporting|Application Hang|SideBySide' } | Select-Object -First 20 TimeCreated,ProviderName,Id,Message | Format-List | Out-String -Width 400
'== WER report queue'
Get-ChildItem 'C:\ProgramData\Microsoft\Windows\WER\ReportQueue','C:\ProgramData\Microsoft\Windows\WER\ReportArchive',"$env:LOCALAPPDATA\CrashDumps" -ErrorAction SilentlyContinue | Select-Object FullName,LastWriteTime | Format-Table -AutoSize | Out-String -Width 300
'== font cache services'
Get-Service FontCache* -ErrorAction SilentlyContinue | Select-Object Name,Status | Format-Table -AutoSize | Out-String
'== fontconfig cache folder'
Get-ChildItem "$env:LOCALAPPDATA\fontconfig","$env:TEMP\fontconfig" -Recurse -Force -ErrorAction SilentlyContinue | Select-Object FullName,Length,LastWriteTime | Format-Table -AutoSize | Out-String -Width 300
