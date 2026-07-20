from pathlib import Path

import pytest

from app.domain.errors import InfrastructureError
from app.infrastructure.storage.temporary_storage import TemporaryStorageManager

pytestmark = pytest.mark.unit


def test_path_for_never_uses_the_original_filename(tmp_path: Path) -> None:
    """08-testes.md SS19: a malicious/unexpected original filename must
    never reach the filesystem path — internal filenames are always
    derived purely from internal UUIDs."""
    manager = TemporaryStorageManager(base_dir=str(tmp_path), max_bytes=10**9)

    path = manager.path_for(migration_id="migration-1", item_id="item-1")

    assert path.name == "item-1.tmp"
    assert "../" not in str(path)
    assert str(tmp_path) in str(path)


def test_path_for_creates_parent_directories(tmp_path: Path) -> None:
    manager = TemporaryStorageManager(base_dir=str(tmp_path), max_bytes=10**9)

    path = manager.path_for(migration_id="migration-1", item_id="item-1")
    path.write_bytes(b"hello")

    assert path.exists()
    assert path.read_bytes() == b"hello"


def test_delete_is_a_no_op_when_the_file_never_existed(tmp_path: Path) -> None:
    manager = TemporaryStorageManager(base_dir=str(tmp_path), max_bytes=10**9)
    path = manager.path_for(migration_id="migration-1", item_id="item-1")

    manager.delete(path)  # must not raise


def test_delete_removes_an_existing_temp_file(tmp_path: Path) -> None:
    manager = TemporaryStorageManager(base_dir=str(tmp_path), max_bytes=10**9)
    path = manager.path_for(migration_id="migration-1", item_id="item-1")
    path.write_bytes(b"hello")

    manager.delete(path)

    assert not path.exists()


def test_check_capacity_rejects_when_the_temp_directory_is_already_full(tmp_path: Path) -> None:
    manager = TemporaryStorageManager(base_dir=str(tmp_path), max_bytes=100)
    existing = manager.path_for(migration_id="migration-1", item_id="item-1")
    existing.write_bytes(b"x" * 90)

    with pytest.raises(InfrastructureError) as exc_info:
        manager.check_capacity(additional_bytes=20)

    assert exc_info.value.code == "TEMP_STORAGE_FULL"


def test_check_capacity_allows_a_download_within_the_limit(tmp_path: Path) -> None:
    manager = TemporaryStorageManager(base_dir=str(tmp_path), max_bytes=100)
    existing = manager.path_for(migration_id="migration-1", item_id="item-1")
    existing.write_bytes(b"x" * 10)

    manager.check_capacity(additional_bytes=20)  # must not raise
