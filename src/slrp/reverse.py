import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from slrp._constants import CONTENT_SECTION, DIFF_SECTION, SEPARATOR
from slrp._filtering import FileFilter

logger = logging.getLogger(__name__)


@dataclass
class ReversedFile:
    path: str
    content: str


class AggregatedFileParser:
    _FILE_PREFIX = "FILE: "
    _SKIP_MARKERS: ClassVar[set[str]] = {"[file not found on disk]"}

    def parse(self, text: str) -> list[ReversedFile]:
        entries: list[ReversedFile] = []

        for file_path, raw_body in self._split_blocks(text):
            content = self._extract_content(raw_body)
            if content is None:
                continue
            if content.strip() in self._SKIP_MARKERS:
                logger.warning(f"Skipping {file_path}: placeholder content")
                continue
            entries.append(ReversedFile(path=file_path, content=content))

        return entries

    def _split_blocks(self, text: str) -> list[tuple[str, str]]:
        lines = text.split("\n")
        blocks: list[tuple[str, str]] = []
        i = 0
        n = len(lines)

        while i < n:
            if lines[i].rstrip() == SEPARATOR:
                if i + 1 < n and lines[i + 1].startswith(self._FILE_PREFIX):
                    file_path = lines[i + 1][len(self._FILE_PREFIX) :].strip()

                    j = i + 2
                    while j < n and lines[j].rstrip() != SEPARATOR:
                        j += 1
                    body_start = j + 1

                    body_end = body_start
                    while body_end < n:
                        if (
                            lines[body_end].rstrip() == SEPARATOR
                            and body_end + 1 < n
                            and lines[body_end + 1].startswith(self._FILE_PREFIX)
                        ):
                            break
                        body_end += 1

                    while body_end > body_start and lines[body_end - 1].strip() == "":
                        body_end -= 1

                    raw_body = "\n".join(lines[body_start:body_end])
                    if raw_body and not raw_body.endswith("\n"):
                        raw_body += "\n"
                    blocks.append((file_path, raw_body))
                    i = body_end
                    continue
            i += 1

        return blocks

    @staticmethod
    def _extract_content(raw_body: str) -> str | None:
        if CONTENT_SECTION in raw_body:
            idx = raw_body.index(CONTENT_SECTION)
            after = raw_body[idx + len(CONTENT_SECTION) :]
            return after.removeprefix("\n")

        if DIFF_SECTION in raw_body:
            return None

        stripped = raw_body.lstrip("\n")
        if stripped.startswith("diff --git "):
            return None

        return raw_body


class ReverseAggregator:
    def __init__(
        self,
        aggregated_path: Path,
        base_dir: Path,
        *,
        dry_run: bool = False,
        include_patterns: set[str] | None = None,
        exclude_patterns: set[str] | None = None,
    ):
        self._aggregated_path = aggregated_path.resolve()
        self._base_dir = base_dir.resolve()
        self._dry_run = dry_run
        self._filter = FileFilter(include=include_patterns, exclude=exclude_patterns, use_default_ignores=False)

    def run(self) -> None:
        text = self._aggregated_path.read_text(encoding="utf-8")
        entries = AggregatedFileParser().parse(text)

        if not entries:
            logger.error("No file entries with content found in the aggregated file")
            sys.exit(1)

        entries = [e for e in entries if self._filter.match(e.path.replace("\\", "/"))]
        logger.info(f"Reversing {len(entries)} file(s) into {self._base_dir}")

        written = 0
        errors = 0

        for entry in entries:
            target = self._base_dir / entry.path
            try:
                target.resolve().relative_to(self._base_dir)
            except ValueError:
                logger.error(f"Path escapes base directory, skipping: {entry.path}")
                errors += 1
                continue

            if self._dry_run:
                logger.info(f"[dry-run] Would write: {entry.path} ({len(entry.content)} bytes)")
                written += 1
                continue

            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(entry.content, encoding="utf-8")
                logger.info(f"Wrote: {entry.path}")
                written += 1
            except OSError as exc:
                logger.error(f"Failed to write {entry.path}: {exc}")
                errors += 1

        action = "Would write" if self._dry_run else "Written"
        logger.info(f"{action}: {written} | Errors: {errors}")
