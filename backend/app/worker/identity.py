import socket
import uuid


def resolve_worker_id() -> str:
    """Derive a stable worker ID from the container hostname.

    Using the hostname (stable for the lifetime of a container) instead of a
    fresh UUID per process start avoids piling up one `workers` row per
    restart while the MVP still runs a single worker container
    (05-modelo-dados.md SS31). Falls back to a random ID if the hostname is
    ever unavailable.
    """
    try:
        return socket.gethostname()
    except OSError:
        return str(uuid.uuid4())
