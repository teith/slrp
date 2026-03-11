from __future__ import annotations

from pathlib import Path

from slrp._constants import SEPARATOR
from slrp.backup import create_backup, list_backups, restore_backup


class TestCreateBackup:
    def test_creates_backup_file(self, tmp_path: Path):
        (tmp_path / "a.py").write_text("content_a\n")
        (tmp_path / "b.py").write_text("content_b\n")
        result = create_backup(["a.py", "b.py"], tmp_path)
        assert result is not None
        assert result.exists()
        text = result.read_text()
        assert "content_a" in text
        assert "content_b" in text
        assert "Files: 2" in text

    def test_returns_none_when_no_files_exist(self, tmp_path: Path):
        result = create_backup(["missing.py"], tmp_path)
        assert result is None

    def test_skips_missing_files(self, tmp_path: Path):
        (tmp_path / "exists.py").write_text("here\n")
        result = create_backup(["exists.py", "gone.py"], tmp_path)
        assert result is not None
        text = result.read_text()
        assert "here" in text
        assert "Files: 1" in text

    def test_backup_in_slrp_dir(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x\n")
        result = create_backup(["f.py"], tmp_path)
        assert result is not None
        assert ".slrp/backups" in str(result)

    def test_backup_has_timestamp_name(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("x\n")
        result = create_backup(["f.py"], tmp_path)
        assert result is not None
        assert result.stem[0:8].isdigit()

    def test_uses_aggregation_format(self, tmp_path: Path):
        (tmp_path / "f.py").write_text("code\n")
        result = create_backup(["f.py"], tmp_path)
        assert result is not None
        text = result.read_text()
        assert SEPARATOR in text
        assert "FILE: f.py" in text


class TestListBackups:
    def test_no_backup_dir(self, tmp_path: Path):
        assert list_backups(tmp_path) == []

    def test_empty_backup_dir(self, tmp_path: Path):
        (tmp_path / ".slrp" / "backups").mkdir(parents=True)
        assert list_backups(tmp_path) == []

    def test_returns_sorted_descending(self, tmp_path: Path):
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        (backup_dir / "20250101T000000.txt").write_text("old\n")
        (backup_dir / "20250301T120000.txt").write_text("new\n")
        (backup_dir / "20250201T060000.txt").write_text("mid\n")
        backups = list_backups(tmp_path)
        assert len(backups) == 3
        assert backups[0].stem == "20250301T120000"
        assert backups[-1].stem == "20250101T000000"

    def test_ignores_non_txt(self, tmp_path: Path):
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        (backup_dir / "20250101T000000.txt").write_text("backup\n")
        (backup_dir / "notes.md").write_text("not a backup\n")
        assert len(list_backups(tmp_path)) == 1


class TestRestoreBackup:
    def _make_backup(self, tmp_path: Path, files: dict[str, str]) -> Path:
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        backup = backup_dir / "20250101T000000.txt"
        parts = [f"Backup: 20250101T000000\nFiles: {len(files)}\n\n"]
        for path, content in files.items():
            parts.append(f"{SEPARATOR}\nFILE: {path}\n{SEPARATOR}\n{content}\n\n")
        backup.write_text("".join(parts))
        return backup

    def test_restores_files(self, tmp_path: Path):
        backup = self._make_backup(tmp_path, {"a.py": "restored_a\n", "b.py": "restored_b\n"})
        (tmp_path / "a.py").write_text("modified\n")
        count = restore_backup(backup, tmp_path)
        assert count == 2
        assert (tmp_path / "a.py").read_text() == "restored_a\n"
        assert (tmp_path / "b.py").read_text() == "restored_b\n"

    def test_dry_run(self, tmp_path: Path):
        backup = self._make_backup(tmp_path, {"f.py": "content\n"})
        count = restore_backup(backup, tmp_path, dry_run=True)
        assert count == 1
        assert not (tmp_path / "f.py").exists()

    def test_creates_parent_dirs(self, tmp_path: Path):
        backup = self._make_backup(tmp_path, {"deep/nested/f.py": "content\n"})
        count = restore_backup(backup, tmp_path)
        assert count == 1
        assert (tmp_path / "deep/nested/f.py").exists()

    def test_empty_backup(self, tmp_path: Path):
        backup_dir = tmp_path / ".slrp" / "backups"
        backup_dir.mkdir(parents=True)
        backup = backup_dir / "empty.txt"
        backup.write_text("Backup: empty\nFiles: 0\n\n")
        count = restore_backup(backup, tmp_path)
        assert count == 0

    def test_rejects_path_traversal(self, tmp_path: Path):
        backup = self._make_backup(tmp_path, {"../escape.py": "bad\n"})
        count = restore_backup(backup, tmp_path)
        assert count == 0
        assert not (tmp_path.parent / "escape.py").exists()
