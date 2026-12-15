# WX MCP Local / 無邪本地 MCP 接入工具

OSS-001 · derived from Windows V1.1 · public review candidate (not a verified production installer)

Windows PowerShell 5.1+ helper for persisting an existing authorized Tunnel Client connection to Google Stitch. It is an installation and operations wrapper, not the tunnel client or a generic MCP server. Third-party binaries, accounts and credentials are not bundled.

## Current capabilities

- Prompt for the user's own trusted tunnel-client.exe path and existing tunnel ID.
- Store the user's Runtime and Stitch API keys using Windows CurrentUser DPAPI/CLIXML; use process-scoped environment variables for the client.
- Configure a limited same-user logon task, delayed start, restart attempts, start/stop/status shortcuts, and local health checks.
- Preserve an existing matching profile or recreate a missing Stitch profile. Includes a separate experimental Stitch V1/V2 discovery and endpoint migration script.

## Prerequisites and operation

Obtain the authorized tunnel client separately; the historical package targeted version 0.0.23. Confirm your own cloud tunnel and connector already exist, and that the Google Stitch key and tunnel Runtime key have appropriate permissions. Use a trusted client and trusted local profile only. Read the script and back up your existing private configuration locally before testing.

From Windows PowerShell under your own Windows account:

    .\WX-MCP.ps1 -Mode Install
    .\WX-MCP.ps1 -Mode Status
    .\WX-MCP.ps1 -Mode Start
    .\WX-MCP.ps1 -Mode Stop

The installer changes local configuration and scheduled tasks. Stop existing dedicated instances before installation; do not run in a live environment until reviewed. Do not disable organizational execution policies. Never supply an admin API key or send keys to chat.

Scheduled task: WX-MCP-Local-Stitch. Configuration is in %LOCALAPPDATA%\WX-MCP-Local; the Stitch profile is under %APPDATA%\tunnel-client. Do not publish settings, credentials, profiles, backups or logs. DPAPI does not protect against malicious software running as the same user. Check localhost health and verify actual read-only tool discovery from a new authorized chat. Task state alone does not prove connectivity.

To remove auto-start, stop the dedicated task and unregister only WX-MCP-Local-Stitch after verifying its identity; remove local credentials separately if no longer needed. Do not delete cloud resources or unrelated tasks.

## Stitch V2

See [stitch/README.md](stitch/README.md). The migration is experimental; not a release guarantee.

## Review status

The historical source was adapted to remove personal identifiers, absolute local paths and private project specifications. Current public scripts have not been executed on Windows or parsed by a PowerShell runtime in this review. The installer is not yet a stable public release. See [REVIEW.md](REVIEW.md). Original wrapper contributions are under the repository [MIT license](../../LICENSE); third-party services and the client are subject to their own terms.
