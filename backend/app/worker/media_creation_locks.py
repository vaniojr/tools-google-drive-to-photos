"""Per-user locks serializing Google Photos media item creation
(09-google-api.md SS75: "wait for one batchCreate request to complete
before starting the next for the same user"). A single dict, module-level
for the worker process's lifetime — proportionate for the MVP's single/
small-multi-user scope (DEC-023/DEC-024); an eviction policy would be
premature complexity at this scale.
"""

import asyncio

_locks: dict[str, asyncio.Lock] = {}


def get_media_creation_lock(user_id: str) -> asyncio.Lock:
    if user_id not in _locks:
        _locks[user_id] = asyncio.Lock()
    return _locks[user_id]
