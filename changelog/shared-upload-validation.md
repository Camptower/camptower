## Shared receipt and consent upload validation

- Add strict PDF structural parsing and bounded JPEG/PNG decoding after existing receipt signature/MIME checks.
- Preserve the 5 MiB receipt limit and HEIC signature-only compatibility; consent may select a 10 MiB cap and PDF/JPEG/PNG allowlist.
- Structural parsing is not malware scanning.
