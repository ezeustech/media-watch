$ErrorActionPreference='Stop'
$root=$PSScriptRoot
$dependencies=Get-Content -LiteralPath (Join-Path $root 'dependencies.json') -Raw|ConvertFrom-Json
$vendor=Join-Path $root 'vendor';[void][IO.Directory]::CreateDirectory($vendor)
foreach($name in @('python','webview2')){
    $entry=$dependencies.$name
    $archive=Join-Path $vendor ($name+'-pinned.zip')
    if(-not(Test-Path -LiteralPath $archive)){Invoke-WebRequest -UseBasicParsing -Uri $entry.url -OutFile $archive}
    if((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ine $entry.sha256){throw ('Dependency checksum mismatch: '+$name)}
    $destination=if($name -eq 'python'){Join-Path $root 'runtime\python'}else{Join-Path $vendor 'webview2'}
    Expand-Archive -LiteralPath $archive -DestinationPath $destination -Force
}
@('python313.zip','.','..\..')|Set-Content -LiteralPath (Join-Path $root 'runtime\python\python313._pth') -Encoding ASCII
[void][IO.Directory]::CreateDirectory((Join-Path $root 'licenses'))
Copy-Item -LiteralPath (Join-Path $root 'runtime\python\LICENSE.txt') -Destination (Join-Path $root 'licenses\PYTHON.txt') -Force
Copy-Item -LiteralPath (Join-Path $vendor 'webview2\LICENSE.txt') -Destination (Join-Path $root 'licenses\WEBVIEW2.txt') -Force
Copy-Item -LiteralPath (Join-Path $vendor 'webview2\NOTICE.txt') -Destination (Join-Path $root 'licenses\WEBVIEW2-NOTICE.txt') -Force
