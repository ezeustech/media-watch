# Contributing

Keep monitoring behavior explicit and safe. New installations must not discover or activate private services automatically, and validation must not modify media files. Changes to download control require clear opt-in behavior and tests using a fake client.

Use isolated state and mock service connections for automated checks. Never run tests that pause real downloads, write to a live media library, or extract private credentials. Test missing dependencies, malformed saved settings, disconnected services, cancellation, and first-run behavior as well as successful requests.

Builds must use pinned official dependency packages with verified hashes and included licenses. Public archives must exclude state, credentials, logs, local configuration, and private fixtures. Inspect both the runtime and source ZIPs before publishing.

For bug reports, provide the version, Windows build, reproduction, and expected/actual behavior. Redact personal paths, media names where appropriate, server addresses, and credentials.

Contributions must be compatible with GPL-3.0 and retain third-party notices. Disclose substantial AI assistance; AI-generated changes still require validation and review.
