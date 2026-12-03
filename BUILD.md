# Build and verification

On Windows x64 with .NET Framework 4.8 and Windows PowerShell 5.1:

```powershell
powershell.exe -NoProfile -File .\Restore-Dependencies.ps1
powershell.exe -NoProfile -File .\Build-Desktop.ps1 -SdkRoot .\vendor\webview2 -OutputFolder .
.\runtime\python\python.exe .\test_extended.py
.\runtime\python\python.exe .\test_configuration.py
powershell.exe -NoProfile -File .\Build-Release.ps1 -SkipBuild
```

Or run `Build-Release.ps1` without `-SkipBuild` to restore dependencies and compile before packaging. `-OutputDirectory` selects the artifact directory. Runtime and source ZIPs plus `SHA256SUMS.txt` are produced there.

Dependencies are pinned in `dependencies.json`, retrieved from official HTTPS locations, and SHA-256 checked. Public packages use an explicit allowlist and reject nonempty service/media defaults. `state`, development logs, backups, private settings and credentials are excluded.

Tests use disposable state and mock service mutations. Configuration tests exercise actual current-user Windows DPAPI. UI testing should set `MW_PORT` to an unused local port and `MW_STATE_DIR` to a disposable directory before launching, so it cannot attach to a running production monitor. The desktop host supports these variables and does not register itself as the companion app in test mode. These variables are diagnostic overrides, not remote listening settings; binding remains loopback.

The desktop output is an unsigned Windows GUI executable. WebView2 Evergreen must already be available. No compiler or external Python is needed to run the packaged app.
