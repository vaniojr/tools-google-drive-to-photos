import csv
from pathlib import Path

CSV_INJECTION_PREFIXES = ("=", "+", "-", "@")


def neutralize_csv_cell(value: str) -> str:
    """Prevents CSV injection (08-testes.md SS28, OWASP CSV Injection): a
    cell beginning with =, +, - or @ can be interpreted as a spreadsheet
    formula by Excel/Sheets when the exported file is opened there.
    Prefixing with a single quote forces the cell to be read as plain
    text instead of evaluated."""
    if value and value[0] in CSV_INJECTION_PREFIXES:
        return f"'{value}"
    return value


def write_csv(path: Path, *, header: list[str], rows: list[list[str]]) -> int:
    """Writes `header` followed by `rows` to `path`, neutralizing every
    cell against CSV injection, and returns the resulting file size in
    bytes. Every value must already be a string — callers are
    responsible for formatting numbers/dates before calling this."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow([neutralize_csv_cell(cell) for cell in row])
    return path.stat().st_size
