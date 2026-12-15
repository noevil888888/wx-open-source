# OSS-002 · Import review (2026-12-15)

- Source recovered: Wuxie Knowledge Scanner V1.0, seven files; six functional/dependency files preserved byte-for-byte; documentation adapted for public use.
- Tests: 6/6 original tests passed (counts, HTML, XML, redaction, local/cache, partial scan). No real notebooks or cloud accounts used.
- Local mode is suitable for evaluation. OneNote COM and Graph need real Windows/account acceptance, permission and pagination/throttling tests.
- Add automated CI on supported Python/Windows/Linux versions, packaging, representative synthetic examples, more parser/error/cache tests and security regression tests.
- Improve output privacy, including arbitrary output paths; document that ignore rules cannot guarantee prevention of accidental disclosure. Do not publish real reports or caches.
- Consider PDF/Office extraction, OCR, semantic duplicates and additional cloud providers in later versions; these are not currently implemented.
- Confirm rights to all contributions/dependencies and supported versions prior to a stable release. No claim of external open-source grant eligibility.
