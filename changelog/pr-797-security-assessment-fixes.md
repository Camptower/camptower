# Security assessment fixes (#797)

## Summary

- Prevent caching of private receipt responses.
- Keep booking restoration and financial deletion audits consistent during concurrent requests.
- Verify the synthetic DAST target before scanning and retain scanner findings in CI artifacts.

## Changed files

- `src/billing/views.py` and `src/billing/services.py`
- `.github/workflows/dast.yml` and `scripts/dast-lifecycle.sh`
- Focused regression tests in `tests/`

## Tests and open points

Targeted regression and integration tests passed locally with synthetic data. Ruff, shell syntax, and diff checks passed. The full CI suite and DAST retest on this PR revision are pending.
