# Stitch V1/V2 compatibility (experimental)

Adapted from WX-Stitch-V2. Requires an existing WX MCP Local installation and the same Windows account. Does not create a cloud tunnel or modify design projects.

    .\Stitch.ps1 -Mode Check

Check inspects the local profile, makes a local verified profile backup and discovers tools from the configured and target Google Stitch endpoints. It uses the locally saved Stitch credential; it does not switch endpoints or restart the scheduled task.

Only after separate review and a successful check, with no in-flight requests, use -Mode V2 or -Mode V1 to switch the dedicated profile. Explicit confirmation is required; the dedicated task is restarted. The script attempts rollback on restart failure. Verify actual read-only discovery and local health separately; a running task is not proof of connectivity. No design file writes are performed by this script. Keep the profile backup private. If the profile must be recreated, the installer defaults to the original /mcp endpoint.

Not runtime-tested in this review. SSE parsing, rollback, profile validation, endpoint persistence and concurrency need further verification. No private project identifiers or test specifications are distributed.
