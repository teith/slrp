from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def make_files(tmp_path: Path):
    def _make(files: dict[str, str]) -> Path:
        for name, content in files.items():
            p = tmp_path / name
            p.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                p.write_bytes(content)
            else:
                p.write_text(content, encoding="utf-8")
        return tmp_path

    return _make
