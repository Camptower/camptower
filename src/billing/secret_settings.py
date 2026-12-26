"""Read and normalize the active Django secret key configuration."""

from __future__ import annotations

from django.conf import settings


def get_configured_secret_keys() -> tuple[str, tuple[str, ...]]:
    """Return the primary secret and ordered, nonempty unique fallback secrets.

    The primary secret is returned exactly as configured. Fallback values are
    converted to strings and stripped before empty and duplicate values are
    removed.
    """
    primary = str(settings.SECRET_KEY)
    seen = {primary}
    fallbacks: list[str] = []
    for candidate in getattr(settings, "SECRET_KEY_FALLBACKS", ()):
        normalized = str(candidate).strip()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        fallbacks.append(normalized)
    return primary, tuple(fallbacks)
