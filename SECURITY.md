# Security reports

Media Watch stores service credentials and can pause/resume downloads when its optional storage guard is enabled. Public binaries are unsigned and have not received an independent security audit.

For suspected vulnerabilities, use GitHub private vulnerability reporting if available. Otherwise open a minimal issue asking for a private reporting channel, without posting exploit details, credentials, personal media data, or service addresses.

Include the version, affected entry point, required access, expected impact, and a reproduction using synthetic data. Never attach the entire `state` directory. Review exported reports before sharing.

The server is intended only for loopback access on the user's PC. Do not expose it publicly. Windows DPAPI protects credentials at rest for the current account; it does not prevent another program running under that account from reading them.

Download official release assets and verify their published hashes. A matching checksum verifies file consistency, not an independent trust assessment. There is no guaranteed support window, response time, or bounty program.
