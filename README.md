<div align="center">

# Media Watch

A local Windows dashboard for media-server health, downloads, storage, and file validation.

![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D4?style=flat-square)
![Version](https://img.shields.io/badge/version-2.1.0-087CFA?style=flat-square)
![License](https://img.shields.io/badge/license-GPL--3.0-65B890?style=flat-square)
![Development](https://img.shields.io/badge/development-AI--assisted-9678D3?style=flat-square)

**[Download for Windows](https://github.com/ezeustech/media-watch/releases/download/v2.1.0/MediaWatch-2.1.0-win-x64.zip)** · [Get started](#get-started) · [Framewell companion](https://github.com/ezeustech/framewell) · [AI transparency](AI_TRANSPARENCY.md)

</div>

Media Watch brings your download queue, available storage, active Jellyfin streams, service status, and sampled file checks into one view. Its 33 themes, compact/comfortable layouts, configurable widgets, and companion shortcuts match [Framewell](https://github.com/ezeustech/framewell).

**Extract the ZIP and open `MediaWatch.exe`.** Python is included; no Python installation or terminal commands are needed. New installations start without connected services or personal media paths. Add only the connections and folders you want to monitor in Settings.

This is an **unsigned, early-stage Windows application**, tested locally and with isolated regression tests. It does not guarantee complete file integrity, flawless playback, or the best available video release. See [validation and limits](#validation-and-limits).

## Get started

1. Download the **`win-x64.zip`** release asset and extract the entire archive to a writable local folder.
2. Open **`MediaWatch.exe`**. Keep its included support files and runtime folder together.
3. In **Settings**, configure the services you use, your media folders and drives, and optional FFmpeg/FFprobe paths.
4. Review the monitoring preferences. **The storage guard is off by default**; enable it only if you want Media Watch to pause and resume eligible qBittorrent downloads when disk space is tight.

Supported platform: Windows 10/11 x64 with .NET Framework 4.8 and Microsoft Edge WebView2 Runtime. Standard current Windows installations usually provide these; the desktop host explains missing prerequisites. FFmpeg and FFprobe are optional external tools required for sampled media validation and are not bundled. No account with Media Watch, GitHub, or an AI provider is required to use the app.

The monitor is available only on this PC at `http://127.0.0.1:8787`. Closing the desktop window leaves the background monitor running. It is not a public remote-administration service and should not be exposed through a reverse proxy or router port forward.

## What it includes

| Area | Behavior |
| --- | --- |
| Overview | Storage, queue activity, file-check results, active streams, service health, and recent activity in configurable widgets. |
| Downloads | qBittorrent progress, remaining bytes, transfer rate, and storage-budget information. |
| Library checks | Sampled container/stream checks, English audio/subtitle detection, duration, audio decode, and video decode when tools are configured. |
| Streaming | Jellyfin's reported direct-play/transcode information and active sessions. This observes playback; it does not change quality settings. |
| Connections | Optional Jellyfin, Sonarr, Radarr, Prowlarr, qBittorrent, Seerr, and Bazarr connections. Credentials stay in a Windows-encrypted local store. |
| Personalization | All 33 Framewell palettes, optional theme following, density, motion preference, overview widgets, and monitoring intervals. |
| Reliability | Atomic preferences, visible stale/offline status, bounded background commands, worker error reporting, and rotating local logs. |
| Diagnostics | An allowlisted export with service status, storage totals, check counts, and worker timestamps. Credentials, media titles, local paths, and activity messages are excluded. |

Media Watch monitors existing tools. It does not download movies on its own, configure indexers, install media servers, or delete library files.

## Using it with Framewell

Launch each app once or select its location in companion settings. Framewell can open Media Watch and request its health summary; Media Watch can follow Framewell's theme and open its profiles interface.

When the connected Framewell installation reports an active Gaming Mode session, Media Watch pauses background media checks and storage interventions. It does not silently start stopped media services. Both applications also work independently.

The shared design does not mean every feature is identical: Framewell manages PC sessions and has a verified self-updater; Media Watch monitors media services and uses its release download for manual upgrades.

## Storage guard

The optional guard compares configured free-space thresholds and queued download bytes with a reserve. Below the critical free-space threshold, it pauses active, non-forced downloads. It only resumes downloads recorded as paused by this guard, in queue order, when the budget allows.

Manually paused and forced downloads are not overridden. Preallocation, downloads sharing folders, and other applications writing to the same drive can make estimates conservative or incomplete. This is a preventive check, not a disk quota. Review its recent activity when diagnosing a paused queue.

## Validation and limits

Checks wait for files to stabilize and inspect samples rather than decoding an entire library. They can identify missing tagged English audio/subtitles, decode errors in sampled sections, and some container/timing concerns. A passing sample does **not** prove every frame is intact, language tags are accurate, subtitles are synchronized, or episode metadata is correct.

Validation does not quarantine, delete, replace, or re-encode your files. Video quality labels reflect server-reported playback information and cannot certify the source master, display calibration, or network capacity.

## Settings, privacy, and upgrades

Local settings, credentials, reports, and logs live in `state` beside the application. Connection secrets are encrypted for the current Windows account using DPAPI. They are not portable to another Windows account; enter them again after moving to a new PC. Encryption at rest does not protect against another program running as you.

Media Watch has no telemetry or AI service. It contacts only configured services and explicitly selected external links. The local API limits requests to loopback, validates the Host header, and requires same-origin requests plus a per-process token for changes. HTTPS certificates are verified for configured HTTPS services; credentials are not forwarded across redirects.

To upgrade, choose **Stop monitor and close** in Settings, back up `state`, then extract the new release into the same folder. Keep your existing `state` directory; public packages contain no personal settings. Reopening the desktop app resumes the monitor. See [configuration](CONFIGURATION.md) and [build instructions](BUILD.md) for details. Verify the release's `SHA256SUMS.txt` if checking download integrity. Checksums do not replace code signing or an independent audit.

## Development and reporting

Source releases include the Python monitor, HTML interface, Windows desktop host, build scripts, and tests. The build downloads pinned official Python and WebView2 packages and checks their SHA-256 hashes. It packages an explicit file list rather than copying a working installation.

Report ordinary defects using the repository's issue templates. Include the app version, Windows version, and reproducible steps. Do not upload your full `state` directory, service API keys, or unreviewed logs. See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## AI transparency and credits

Implementation, design, troubleshooting, tests, documentation, and release preparation used substantial OpenAI Codex/ChatGPT assistance under the project owner's direction. AI-assisted tests can share mistakes with the implementation and do not constitute independent review. The app itself does not require or call an AI model. See [AI_TRANSPARENCY.md](AI_TRANSPARENCY.md).

Media Watch is distributed under GPL-3.0, with separate licenses for bundled Python and Microsoft WebView2 components. See [LICENSE.txt](LICENSE.txt) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). Theme names reference fictional characters; no character art, game assets, films, or proprietary media content is bundled. This project is not affiliated with Microsoft, Apple, Jellyfin, the connected services, or the franchises referenced by its palettes.
