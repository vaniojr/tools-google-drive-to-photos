import pytest

from app.domain.album_naming import MAX_ALBUM_TITLE_LENGTH, plan_album_titles

pytestmark = pytest.mark.unit


def test_a_single_folder_gets_its_bare_name() -> None:
    assert plan_album_titles(["Japan"]) == ["Japan"]


def test_a_second_folder_with_the_same_name_gets_suffix_2() -> None:
    """08-testes.md SS6 Example Album Naming Tests."""
    assert plan_album_titles(["Japan", "Japan"]) == ["Japan", "Japan (2)"]


def test_a_fourth_folder_with_the_same_name_gets_suffix_4() -> None:
    """08-testes.md SS6: Japan, Japan (2), Japan (3) already exist -> Japan (4)."""
    assert plan_album_titles(["Japan", "Japan", "Japan", "Japan"]) == [
        "Japan",
        "Japan (2)",
        "Japan (3)",
        "Japan (4)",
    ]


def test_unrelated_names_never_collide() -> None:
    assert plan_album_titles(["Japan", "Brazil", "Portugal"]) == ["Japan", "Brazil", "Portugal"]


def test_similar_but_different_names_do_not_collide() -> None:
    assert plan_album_titles(["Japan", "Japan Trip", "japan"]) == ["Japan", "Japan Trip", "japan"]


def test_internal_and_surrounding_whitespace_is_normalized_before_comparing() -> None:
    assert plan_album_titles(["Japan", "  Japan  ", "Japan   Trip"]) == [
        "Japan",
        "Japan (2)",
        "Japan Trip",
    ]


def test_special_characters_and_unicode_are_preserved() -> None:
    assert plan_album_titles(["日本 2019!", "日本 2019!"]) == ["日本 2019!", "日本 2019! (2)"]


def test_an_empty_or_blank_name_falls_back_to_a_default_title() -> None:
    assert plan_album_titles(["", "   "]) == ["Untitled", "Untitled (2)"]


def test_a_long_name_is_truncated_leaving_room_for_a_suffix() -> None:
    long_name = "x" * 600

    titles = plan_album_titles([long_name, long_name])

    assert all(len(title) <= MAX_ALBUM_TITLE_LENGTH for title in titles)
    assert titles[1].endswith(" (2)")
    assert titles[0] != titles[1]


def test_truncation_leaves_the_same_room_for_double_and_triple_digit_suffixes() -> None:
    long_name = "x" * 600

    titles = plan_album_titles([long_name] * 11)

    assert titles[10] == titles[0] + " (11)"
    assert len(titles[10]) <= MAX_ALBUM_TITLE_LENGTH
