import logging
from datetime import UTC, datetime
from pathlib import Path

from slrp._constants import BACKUP_DIR, SEPARATOR
from slrp._io import read_file_with_encoding_fallback
from slrp.reverse import AggregatedFileParser

logger = logging.getLogger(__name__)


def create_backup(file_paths: list[str], base_dir: Path) -> Path | None:
    files_to_backup: list[tuple[str, str]] = []
    for rel_path in file_paths:
        absolute = base_dir / rel_path
        content = read_file_with_encoding_fallback(absolute)
        if content is not None:
            files_to_backup.append((rel_path, content))

    if not files_to_backup:
        return None

    backup_dir = base_dir / BACKUP_DIR
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    backup_path = backup_dir / f"{timestamp}.txt"

    with open(backup_path, "w", encoding="utf-8") as f:
        f.write(f"Backup: {timestamp}\n")
        f.write(f"Files: {len(files_to_backup)}\n\n")

        for rel_path, content in files_to_backup:
            f.write(SEPARATOR + "\n")
            f.write(f"FILE: {rel_path}\n")
            f.write(SEPARATOR + "\n")
            f.write(content)
            if not content.endswith("\n"):
                f.write("\n")
            f.write("\n")

    logger.info(f"Backup created: {backup_path}")
    return backup_path


def list_backups(base_dir: Path) -> list[Path]:
    backup_dir = base_dir / BACKUP_DIR
    if not backup_dir.is_dir():
        return []
    backups = sorted(backup_dir.glob("*.txt"), reverse=True)
    return backups


def prune_backups(base_dir: Path, max_backups: int) -> int:
    if max_backups <= 0:
        return 0
    backups = list_backups(base_dir)
    stale = backups[max_backups:]
    for path in stale:
        path.unlink()
        logger.info(f"Pruned old backup: {path.name}")
    return len(stale)


def restore_backup(backup_path: Path, base_dir: Path, *, dry_run: bool = False) -> int:
    text = backup_path.read_text(encoding="utf-8")
    entries = AggregatedFileParser().parse(text)

    if not entries:
        logger.error(f"No file entries found in backup: {backup_path.name}")
        return 0

    restored = 0
    for entry in entries:
        target = base_dir / entry.path
        try:
            target.resolve().relative_to(base_dir)
        except ValueError:
            logger.error(f"Path escapes base directory, skipping: {entry.path}")
            continue

        if dry_run:
            logger.info(f"[dry-run] Would restore: {entry.path}")
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(entry.content, encoding="utf-8")
            logger.info(f"Restored: {entry.path}")
        restored += 1

    return restored
