def compute_backoff_seconds(
    attempt_count: int, *, jitter: float, base_seconds: float = 2.0, max_seconds: float = 60.0
) -> float:
    """Exponential backoff with jitter (10-coding-standards.md SS13.5).

    `jitter` (expected in [0, 1)) is supplied by the caller instead of drawn
    from `random` in here, so the calculation itself stays pure and
    deterministic to test (08-testes.md principle 6: "Keep tests
    deterministic").
    """
    exponential = base_seconds * (2.0**attempt_count)
    return float(min(exponential, max_seconds) + jitter)
