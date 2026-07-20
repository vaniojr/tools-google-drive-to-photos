"""Album title planning for the dry run (09-google-api.md SS39/SS40,
08-testes.md SS6 "Example Album Naming Tests", DEC-012).

Duplicate detection is scoped to the titles being planned within a single
call — never against the user's whole Google Photos library. Even once
Phase 5 introduces `app_albums`, 09-google-api.md SS39 is explicit that
"the application must not claim to detect conflicts against every
user-created album in Google Photos" — only albums the app itself knows
about. For Phase 4, the app does not know about any albums yet (none have
been created), so the only conflicts that can exist are between folders in
the same migration.
"""

MAX_ALBUM_TITLE_LENGTH = 500
# Reserves room for the largest suffix this convention ever produces
# without needing to re-truncate an already-assigned base title
# (09-google-api.md SS40: "reserve enough characters for numeric suffixes",
# example " (999)").
_SUFFIX_RESERVED_CHARS = len(" (999)")
_MAX_BASE_LENGTH = MAX_ALBUM_TITLE_LENGTH - _SUFFIX_RESERVED_CHARS
_FALLBACK_BASE_TITLE = "Untitled"


def _normalize(source_name: str) -> str:
    # Collapses internal whitespace and trims — does not fold case or strip
    # punctuation/Unicode, which SS40 asks to preserve.
    normalized = " ".join(source_name.split())
    return normalized[:_MAX_BASE_LENGTH] if normalized else _FALLBACK_BASE_TITLE


def plan_album_titles(source_names: list[str]) -> list[str]:
    """Given folder display names in processing order, returns the planned
    album title for each one at the same index, applying Google Photos'
    500-character limit and the "Name", "Name (2)", "Name (3)"... duplicate
    convention (DEC-012)."""
    used_counts: dict[str, int] = {}
    titles = []
    for source_name in source_names:
        base = _normalize(source_name)
        count = used_counts.get(base, 0) + 1
        used_counts[base] = count
        titles.append(base if count == 1 else f"{base} ({count})")
    return titles
