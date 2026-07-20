from pathlib import Path

import pytest

from app.application.services.csv_export import neutralize_csv_cell, write_csv

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@"])
def test_neutralizes_a_cell_starting_with_a_formula_prefix(prefix: str) -> None:
    value = f'{prefix}HYPERLINK("http://evil.example")'

    result = neutralize_csv_cell(value)

    assert result == f"'{value}"


def test_leaves_an_ordinary_value_untouched() -> None:
    assert neutralize_csv_cell("vacation-photo.jpg") == "vacation-photo.jpg"


def test_leaves_an_empty_value_untouched() -> None:
    assert neutralize_csv_cell("") == ""


def test_write_csv_returns_the_files_size_and_neutralizes_rows(tmp_path: Path) -> None:
    path = tmp_path / "out.csv"

    size = write_csv(
        path,
        header=["file_name", "status"],
        rows=[["=cmd|'/c calc'!A1", "failed"], ["normal.jpg", "unsupported"]],
    )

    assert size == path.stat().st_size
    content = path.read_text(encoding="utf-8")
    assert "'=cmd" in content
    assert "normal.jpg,unsupported" in content
