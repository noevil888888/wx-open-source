# OSS-001 · Import review (2026-12-15)

Imported the Windows wrapper and Stitch compatibility script as a public review candidate; kept private fitness specifications out. Original personal tunnel ID and absolute drive paths were removed; installer asks for local values. No credential files or proprietary client binary included. Reduced diagnostic disclosure and removed the setup launcher's execution-policy bypass.

Stitch changes: validate the user-configured executable rather than one machine's path; back up only the profile, not credentials; require explicit restart confirmation; allow the startup delay; request stop/restore/restart on failure. These changes are not runtime-tested.

Release blockers:
- PowerShell parser and Pester tests on Windows; clean install, upgrade, duplicate protection, permissions, uninstall and reboot validation.
- Verify actual current tunnel-client CLI options, profile schema, client provenance and upstream distribution terms. Confirm admin UI binds locally.
- Robust structured profile validation and service-specific adapters; do not use untrusted YAML.
- Safer task ownership checks, transactional credential/config updates, endpoint persistence and rollback including timeout/partial-stop failures.
- Validate JSON-RPC/SSE and paginated discovery, real V1/V2 end-to-end calls and concurrency; avoid declaring discovery success as full connectivity.
- Add automated tests using synthetic/mocked credentials, configuration and API responses; confirm public redistribution rights.
