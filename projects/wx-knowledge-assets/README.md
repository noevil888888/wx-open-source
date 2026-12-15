# WX Knowledge Scanner / 無邪知識資產掃描工具

OSS-002 · V1.0.0 · Public review candidate · [繁體中文](README.zh-TW.md)

A read-only inventory of local knowledge assets and accessible OneNote pages. No LLM calls. Reports and caches are local; Graph mode makes authorized requests to Microsoft Graph.

## Features

- Local folders, Markdown/Obsidian and cloned repositories; character/word counts, file sizes, SHA-256 hashes and exact duplicate groups.
- OneNote desktop via Windows COM; optional Microsoft Graph with delegated Notes.Read permission.
- HTML and OneNote XML text extraction, media/attachment reference counts, heuristic credential risk detection.
- SQLite incremental checkpoint; HTML, CSV and JSON reports.

## Quick start

Requires Python 3.10 or later. The local mode uses the standard library. From this directory:

    python scanner.py local --path /path/to/your/notes --out reports/local
    python -m unittest -v test_scanner

On Windows, use the Python launcher (py -3) or start_local.cmd. For OneNote desktop, open the notebooks in a compatible desktop OneNote client, then run start_onenote.cmd or:

    py -3 scanner.py desktop --out reports/onenote

For Graph, register your own Microsoft public-client application with delegated Notes.Read and device-code flow enabled. Install the optional dependency and supply your own application ID:

    python -m pip install -r requirements-graph.txt
    python scanner.py graph --client-id YOUR_CLIENT_ID --out reports/onenote-cloud

Use --authority organizations for organizational accounts if appropriate. Login only through Microsoft's official device authorization. Tokens are held in process memory. Use --force to bypass cache; --max-text-mb controls local text limit (default 32 MiB); --delay controls Graph request pacing.

## Outputs and privacy

report.html, summary.json, inventory.csv, duplicates.csv, binary_duplicates.csv, resources.csv, risks.csv, errors.csv and checkpoint.sqlite. Exit code 0 means discovered scope completed; 2 means partial. Reports contain private metadata, paths, names and hashes even after heuristic redaction. Always store them outside public repositories or in ignored output directories. Do not share raw results. Do not run simultaneous scans against the same output folder.

Text duplicate detection is exact after normalization, not semantic. Binary documents are inventoried, not parsed. No OCR, handwriting recognition, media transcription or exact LLM token count. OneNote attachment references do not establish actual attachment bytes; coverage depends on accessible pages.

## Verification

All six original unit tests passed in a Linux/Python environment on 2026-12-15 using synthetic fixtures. The six source/test/launcher/dependency files were imported byte-for-byte. Windows COM, real Graph account authorization and large-scale performance remain unverified in this review. No user data was scanned. See [review](REVIEW.md).

Licensed under the repository's [MIT license](../../LICENSE), subject to rights in original contributions; third-party dependencies have their own licenses.
