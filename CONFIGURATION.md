# Connections and local data

Open Settings → Connections and setup. Enable only the services you use and enter their HTTP(S) base URLs. Base paths are supported; omit API routes, user information, query strings and fragments.

* Jellyfin: an API key from Dashboard → API Keys. The key needs permission to read current sessions.
* Sonarr, Radarr and Prowlarr: the service's API key from its general settings.
* qBittorrent: its Web UI URL, username and password. Storage protection requires permission to pause/resume torrents and is off by default.
* Seerr and Bazarr: a base URL for availability checks. These checks do not manage requests or subtitles.

Save connections, then use **Test saved connection**. Blank credential fields preserve saved credentials. **Clear saved credentials** removes them. Disabled services are not polled. URLs that redirect API requests must be replaced with the final base URL; credentials are never forwarded across redirects.

Optional local paths select Framewell, FFmpeg and FFprobe. Media validation needs both tools. Choose media folders and monitored drive letters separately, then review reserved/critical storage thresholds. Whole drives are not accepted as media scan roots.

`state/configuration.json` is one atomically written envelope containing service URLs/settings and a DPAPI-encrypted credential blob. Its decrypted credentials are never returned by the API. `state/preferences.json` stores appearance and monitoring choices. Validation cache, guard ownership, activity and logs remain local in `state`; do not upload this folder. Corrupt settings are preserved, with safe defaults and a visible setup message where recovery is possible.

To update, stop the monitor, close the desktop window, back up `state`, and extract the new release into the same folder. Re-enter credentials if moving to a different Windows account or computer. No scheduled task, startup entry or service is installed by the public package.

Framewell discovery reads its per-user `Software\EzeusTech\Framewell` registration or the configured folder. Media Watch records only its own install location at normal desktop launch, allowing companion discovery; this registration does not launch anything at sign-in. Gaming Mode pauses polling and validation. The optional background launcher also respects an active session before starting the monitor.
