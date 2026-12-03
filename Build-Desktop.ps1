param([Parameter(Mandatory=$true)][string]$SdkRoot,[Parameter(Mandatory=$true)][string]$OutputFolder)
$ErrorActionPreference='Stop'
New-Item -ItemType Directory -Path $OutputFolder -Force | Out-Null
Add-Type -AssemblyName System.Drawing
$bitmap=New-Object Drawing.Bitmap 64,64
$g=[Drawing.Graphics]::FromImage($bitmap)
$g.SmoothingMode='AntiAlias';$g.Clear([Drawing.Color]::FromArgb(35,42,53))
$pen=New-Object Drawing.Pen ([Drawing.Color]::FromArgb(130,190,255)),7
$pen.StartCap='Round';$pen.EndCap='Round';$pen.LineJoin='Round'
$points=[Drawing.Point[]]@([Drawing.Point]::new(13,44),[Drawing.Point]::new(13,20),[Drawing.Point]::new(32,38),[Drawing.Point]::new(51,20),[Drawing.Point]::new(51,44))
$g.DrawLines($pen,$points)
$icon=[Drawing.Icon]::FromHandle($bitmap.GetHicon())
$stream=[IO.File]::Create((Join-Path $OutputFolder 'MediaWatch.ico'));$icon.Save($stream);$stream.Dispose();$g.Dispose();$pen.Dispose();$bitmap.Dispose()
Copy-Item (Join-Path $SdkRoot 'lib\net462\Microsoft.Web.WebView2.Core.dll'),(Join-Path $SdkRoot 'lib\net462\Microsoft.Web.WebView2.WinForms.dll'),(Join-Path $SdkRoot 'runtimes\win-x64\native\WebView2Loader.dll') $OutputFolder -Force
$compiler='C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
& $compiler /nologo /target:winexe /platform:x64 /optimize+ "/out:$OutputFolder\MediaWatch.exe" "/win32icon:$OutputFolder\MediaWatch.ico" /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Net.Http.dll /r:System.Web.Extensions.dll "/r:$OutputFolder\Microsoft.Web.WebView2.Core.dll" "/r:$OutputFolder\Microsoft.Web.WebView2.WinForms.dll" (Join-Path $PSScriptRoot 'MediaWatch.cs')
if($LASTEXITCODE -ne 0){throw 'Desktop compilation failed'}
'<?xml version="1.0"?><configuration><startup><supportedRuntime version="v4.0" sku=".NETFramework,Version=v4.8"/></startup><appSettings><add key="EnableWindowsFormsHighDpiAutoResizing" value="true"/></appSettings></configuration>'|Set-Content (Join-Path $OutputFolder 'MediaWatch.exe.config')
