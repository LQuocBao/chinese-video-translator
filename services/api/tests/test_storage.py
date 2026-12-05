from __future__ import annotations

from pathlib import Path

import pytest

from app.core.errors import AppError
from app.providers.storage.local import LocalFilesystemStorage


def test_unicode_and_spaced_storage_key_roundtrip(tmp_path: Path) -> None:
    storage = LocalFilesystemStorage(tmp_path / "Thư Mục Lưu Trữ")
    key = "projects/p1/Video Thử Nghiệm/视频 01.txt"
    payload = "Xin chào Tiếng Việt & 中文测试".encode()

    saved_key = storage.put(key, payload)
    assert saved_key == key
    assert storage.exists(key) is True
    assert storage.get(key) == payload

    with storage.open(key) as fh:
        assert fh.read() == payload

    storage.delete(key)
    assert storage.exists(key) is False


@pytest.mark.parametrize(
    "bad_key",
    [
        "../outside.txt",
        "projects/../../etc/passwd",
        "C:/Windows/win.ini",
        "C:\\Windows\\win.ini",
        "",
        "/",
        "projects/bad<name>.txt",
    ],
)
def test_path_traversal_and_hostile_keys_rejected(tmp_path: Path, bad_key: str) -> None:
    storage = LocalFilesystemStorage(tmp_path / "root")
    with pytest.raises(AppError) as exc_info:
        storage.put(bad_key, b"blocked")
    assert exc_info.value.code == "PATH_NOT_ALLOWED"
    assert exc_info.value.status_code == 403
