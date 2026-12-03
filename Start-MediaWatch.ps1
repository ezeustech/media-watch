param([switch]$Interactive)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$port=8787
$stateRoot=Join-Path $root 'state'
if($env:MW_STATE_DIR){$stateRoot=$env:MW_STATE_DIR}
$stopMarker=Join-Path $stateRoot 'monitor-stop.json'
if($Interactive){if(Test-Path -LiteralPath $stopMarker){Remove-Item -LiteralPath $stopMarker}}
elseif(Test-Path -LiteralPath $stopMarker){return}
if($env:MW_PORT){$port=[int]$env:MW_PORT}
if($port -lt 1024 -or $port -gt 65535){throw 'Invalid local port.'}
if(-not $Interactive){
    $framewellRoot=$null
    try{
        $configurationPath=Join-Path $stateRoot 'configuration.json'
        if(Test-Path -LiteralPath $configurationPath){$framewellRoot=(Get-Content -LiteralPath $configurationPath -Raw|ConvertFrom-Json).settings.framewellPath}
        if(-not $framewellRoot){$framewellRoot=(Get-ItemProperty -LiteralPath 'HKCU:\Software\EzeusTech\Framewell' -Name InstallPath -ErrorAction SilentlyContinue).InstallPath}
        if($framewellRoot){
            if(Test-Path -LiteralPath $framewellRoot -PathType Leaf){$framewellRoot=Split-Path -Parent $framewellRoot}
            foreach($candidate in @($framewellRoot,(Join-Path $framewellRoot 'app'))){
                $sessionPath=Join-Path $candidate 'state\session.json'
                if((Test-Path -LiteralPath $sessionPath) -and (Get-Content -LiteralPath $sessionPath -Raw|ConvertFrom-Json).Active){return}
            }
        }
    }catch{return}
}
if(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue){return}
$python=Join-Path $root 'runtime\python\pythonw.exe'
if(-not(Test-Path -LiteralPath $python -PathType Leaf)){throw 'Extract the complete Media Watch package; the Python runtime is missing.'}
$info=New-Object System.Diagnostics.ProcessStartInfo
$info.FileName=$python
$info.Arguments='"'+(Join-Path $root 'server.py')+'"'
$info.WorkingDirectory=$root
$info.UseShellExecute=$false
$info.CreateNoWindow=$true
$info.WindowStyle=[System.Diagnostics.ProcessWindowStyle]::Hidden
$process=[System.Diagnostics.Process]::Start($info)
try{$process.PriorityClass='BelowNormal'}catch{}
$process.Dispose()
