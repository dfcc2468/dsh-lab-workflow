# 重新编译启动器（Windows PowerShell）
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$src = Get-Content (Join-Path $here 'Launcher.cs') -Raw -Encoding UTF8
$out = Join-Path $here '作业启动器.exe'
Add-Type -TypeDefinition $src `
  -OutputAssembly $out `
  -OutputType WindowsApplication `
  -ReferencedAssemblies 'System.Windows.Forms', 'System.Drawing', 'System.Core' `
  -ErrorAction Stop
Write-Host "built: $out"
