param([string]$OutputDirectory=(Join-Path $PSScriptRoot 'dist'),[switch]$SkipBuild)
$ErrorActionPreference='Stop'
$root=[IO.Path]::GetFullPath($PSScriptRoot)
$output=[IO.Path]::GetFullPath($OutputDirectory)
if($output -eq [IO.Path]::GetPathRoot($output)){throw 'Choose a dedicated output folder.'}
[void][IO.Directory]::CreateDirectory($output)
if(-not $SkipBuild){
    & (Join-Path $root 'Restore-Dependencies.ps1')
    & (Join-Path $root 'Build-Desktop.ps1') -SdkRoot (Join-Path $root 'vendor\webview2') -OutputFolder $root
}
$version='2.1.0'
$stage=Join-Path $output ('staging-'+[guid]::NewGuid().ToString('N'))
$runtime=Join-Path $stage 'runtime';$source=Join-Path $stage 'source'
foreach($folder in @($runtime,$source)){[void][IO.Directory]::CreateDirectory($folder)}
$common=@('server.py','configuration.py','config.json','index.html','themes.json','Start-MediaWatch.ps1','Start-MediaWatch-Hidden.vbs','README.md','AI_TRANSPARENCY.md','CHANGELOG.md','CONTRIBUTING.md','SECURITY.md','LICENSE.txt','THIRD-PARTY-NOTICES.md','dependencies.json','START HERE.txt','BUILD.md','CONFIGURATION.md')
$common+=@(Get-ChildItem -LiteralPath (Join-Path $root 'licenses') -File|ForEach-Object{'licenses\'+$_.Name})
function Copy-Allowed([string[]]$Names,[string]$Destination){
    foreach($name in $Names|Select-Object -Unique){
        if([IO.Path]::IsPathRooted($name) -or $name -match '(?:^|[\\/])(?:state|\.\.|backups|dist)(?:[\\/]|$)'){throw 'Invalid or private release path.'}
        $original=Join-Path $root $name
        if(-not(Test-Path -LiteralPath $original -PathType Leaf)){throw ('Missing release file: '+$name)}
        $target=Join-Path $Destination $name
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
        Copy-Item -LiteralPath $original -Destination $target
    }
}
Copy-Allowed ($common+@('MediaWatch.exe','MediaWatch.exe.config','MediaWatch.ico','Microsoft.Web.WebView2.Core.dll','Microsoft.Web.WebView2.WinForms.dll','WebView2Loader.dll')) $runtime
$python=Join-Path $root 'runtime\python'
$pythonFiles=@(Get-ChildItem -LiteralPath $python -File|ForEach-Object{'runtime\python\'+$_.Name})
Copy-Allowed $pythonFiles $runtime
Copy-Allowed ($common+@('MediaWatch.cs','Build-Desktop.ps1','Build-Release.ps1','Restore-Dependencies.ps1','.gitignore','test_extended.py','test_configuration.py','test_monitor.py')) $source
$config=Get-Content -LiteralPath (Join-Path $runtime 'config.json') -Raw|ConvertFrom-Json
if($config.storageGuard -or $config.ffmpeg -or $config.ffprobe -or $config.gamingState -or $config.drives.Count -or $config.mediaRoots.Count){throw 'Release configuration must contain empty, safe defaults.'}
foreach($folder in @($source,$runtime)){
    $private=Get-ChildItem -LiteralPath $folder -Recurse -File|Where-Object{$_.FullName -match '[\\/](?:state|backups)[\\/]' -or $_.Name -match 'credentials|configuration\.json|session\.json|\.log$'}
    if($private){throw 'Private state reached release staging.'}
}
$runtimeZip=Join-Path $output ('MediaWatch-'+$version+'-win-x64.zip')
$sourceZip=Join-Path $output ('MediaWatch-'+$version+'-source.zip')
Compress-Archive -Path (Join-Path $runtime '*') -DestinationPath $runtimeZip -Force
Compress-Archive -Path (Join-Path $source '*') -DestinationPath $sourceZip -Force
@($runtimeZip,$sourceZip)|ForEach-Object{(Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLowerInvariant()+'  '+[IO.Path]::GetFileName($_)}|Set-Content -LiteralPath (Join-Path $output 'SHA256SUMS.txt') -Encoding ASCII
[pscustomobject]@{Version=$version;RuntimeArchive=$runtimeZip;SourceArchive=$sourceZip;Staging=$stage;PersonalStateIncluded=$false}|ConvertTo-Json
