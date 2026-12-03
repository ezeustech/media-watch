# Third-party components

Media Watch source is GPL-3.0. Component terms below remain applicable to their respective files.

* **Python 3.13.17**, Windows x64 embeddable distribution, Python Software Foundation and contributors. Official source: https://www.python.org/ftp/python/3.13.17/. The bundled runtime includes its original license; a copy is in `licenses/PYTHON.txt`, including bundled-component notices.
* **Microsoft.Web.WebView2 1.0.4370.26**, Microsoft Corporation. Managed WinForms/Core SDK libraries and the x64 loader are distributed under the included SDK license, `licenses/WEBVIEW2.txt`; additional notices are in `licenses/WEBVIEW2-NOTICE.txt`. Official package: https://www.nuget.org/packages/Microsoft.Web.WebView2/1.0.4370.26.
* **Framewell theme catalog**, shared with https://github.com/ezeustech/framewell under GPL-3.0. Themes are color palettes; no character artwork or game assets are included.

The Microsoft Edge WebView2 Evergreen runtime and .NET Framework 4.8 are system prerequisites, not bundled installers. FFmpeg and FFprobe are optional user-configured tools and are not redistributed in this package.

`dependencies.json` records exact download URLs and SHA-256 checksums. `Restore-Dependencies.ps1` verifies these before building. The app itself does not download runtimes or tools automatically.
