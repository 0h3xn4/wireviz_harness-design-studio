# THROWAWAY (R211): confirm two command-line findings on the INSTALLED frozen program, with the
# output going to a file (a script, a CI job or `> file`), no PYTHONUTF8 (a user has none).
param([string]$Src, [string]$Dist)
$ErrorActionPreference = 'Continue'
$Setup = (Get-ChildItem $Dist -Filter '*-windows-x86_64-setup.exe' | Select-Object -First 1).FullName
$p = Start-Process -FilePath $Setup -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CURRENTUSER' -Wait -PassThru
Write-Host "setup exit $($p.ExitCode)"
$App = Join-Path $env:LOCALAPPDATA 'Programs\Harness Design Studio'
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
Remove-Item Env:PYTHONIOENCODING -ErrorAction SilentlyContinue
$env:Path = "$env:SystemRoot\System32;$env:SystemRoot;$App\bin"
$w = Join-Path $env:RUNNER_TEMP 'c'; New-Item -ItemType Directory -Force $w | Out-Null
Copy-Item -Recurse (Join-Path $Src 'src\hds\examples\flatsat') (Join-Path $w 'fs')
Set-Location $w
Write-Host "ANSI code page: $((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Nls\CodePage').ACP); OEM: $((Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Nls\CodePage').OEMCP)"
function Run($tag, $line) {
  Write-Host ""; Write-Host "=== $tag :: $line"
  cmd /c "$line & echo EXIT=!errorlevel!" 2>&1 | Out-Null
  cmd /v:on /c "$line & echo EXIT=!errorlevel!"
  foreach ($f in 'o.txt', 'e.txt') { if (Test-Path $f) { Write-Host "--- $f ($((Get-Item $f).Length) bytes):"; Get-Content $f -Encoding Byte -TotalCount 400 | ForEach-Object { '{0:x2}' -f $_ } | Out-String -Width 2000 | Write-Host; Get-Content $f -Encoding Default | Select-Object -First 6 | ForEach-Object { "  $_" }; Remove-Item $f } }
}
Run 'export pins of a link' 'harness-design-studio wires --project fs --link IF-5 --export p.ods > o.txt 2> e.txt'
Write-Host "p.ods written: $(Test-Path p.ods)"
Run 'pins of a link as TSV' 'harness-design-studio wires --project fs --link IF-5 > o.txt 2> e.txt'
Run 'blocks list' 'harness-design-studio blocks list fs > o.txt 2> e.txt'
Run 'free pins' 'harness-design-studio wires --project fs --free > o.txt 2> e.txt'
Run 'drc to fill in' 'harness-design-studio drc --project fs --to-fill-in > o.txt 2> e.txt'
Run 'project status' 'harness-design-studio drc --project fs > o.txt 2> e.txt'
Run 'wires --link with the folder .' 'cd fs && harness-design-studio wires --project . --link IF-99 > ..\o.txt 2> ..\e.txt & cd ..'
$env:PYTHONUTF8 = '1'
Run 'export pins of a link, PYTHONUTF8=1' 'harness-design-studio wires --project fs --link IF-5 --export p2.ods > o.txt 2> e.txt'
exit 0
