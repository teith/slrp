import logging
import re
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from slrp._constants import CONTENT_SECTION, DIFF_SECTION, SEPARATOR
from slrp._filtering import FileFilter
from slrp._io import generate_directory_tree, read_file_with_encoding_fallback
from slrp.comments import CommentStripper

logger = logging.getLogger(__name__)

_COMMIT_RE = re.compile(r"^commit ([0-9a-f]{7,64})(?:\s|$)")


class DiffOutputMode(Enum):
    DIFF_ONLY = auto()
    CONTENT_ONLY = auto()
    DIFF_AND_CONTENT = auto()


@dataclass
class DiffFileEntry:
    path: Path
    diff_content: str
    commit_hash: str | None = None
    commit_message: str | None = None


class DiffParser:
    def parse(self, diff_text: str) -> list[DiffFileEntry]:
        entries: list[DiffFileEntry] = []
        current_commit_hash: str | None = None
        current_commit_message: str | None = None
        in_commit_header = False

        block_lines: list[str] = []
        block_commit_hash: str | None = None
        block_commit_msg: str | None = None

        for raw_line in diff_text.splitlines(keepends=True):
            stripped = raw_line.rstrip("\n\r")

            m = _COMMIT_RE.match(stripped)
            if m:
                self._flush(entries, block_lines, block_commit_hash, block_commit_msg)
                block_lines = []
                current_commit_hash = m.group(1)[:12]
                current_commit_message = None
                in_commit_header = True
                continue

            if in_commit_header:
                if stripped.startswith("diff --git"):
                    in_commit_header = False
                elif stripped.startswith("    ") and current_commit_message is None:
                    current_commit_message = stripped.strip()
                    continue
                else:
                    continue

            if stripped.startswith("diff --git"):
                self._flush(entries, block_lines, block_commit_hash, block_commit_msg)
                block_lines = [raw_line]
                block_commit_hash = current_commit_hash
                block_commit_msg = current_commit_message
                continue

            block_lines.append(raw_line)

        self._flush(entries, block_lines, block_commit_hash, block_commit_msg)
        return entries

    @staticmethod
    def _flush(
        entries: list[DiffFileEntry],
        lines: list[str],
        commit_hash: str | None,
        commit_msg: str | None,
    ) -> None:
        if not lines:
            return
        path = DiffParser._extract_path(lines)
        if path is None:
            return
        entries.append(
            DiffFileEntry(
                path=Path(path),
                diff_content="".join(lines),
                commit_hash=commit_hash,
                commit_message=commit_msg,
            )
        )

    @staticmethod
    def _extract_path(lines: list[str]) -> str | None:
        plus_path: str | None = None
        minus_path: str | None = None
        for raw in lines:
            line = raw.rstrip("\n\r")
            if line.startswith("+++ b/"):
                plus_path = line[6:]
            elif line.startswith("--- a/"):
                minus_path = line[6:]
            elif line.startswith("@@ "):
                break
        if plus_path and plus_path != "/dev/null":
            return plus_path
        return minus_path


class DiffAggregator:
    def __init__(
        self,
        output_path: Path,
        base_dir: Path,
        *,
        diff_text: str = "",
        diff_source: str = "",
        include_patterns: set[str] | None = None,
        exclude_patterns: set[str] | None = None,
        mode: DiffOutputMode = DiffOutputMode.DIFF_ONLY,
        strip_comments: bool = False,
    ):
        self._diff_text = diff_text
        self._diff_source = diff_source
        self._output_path = output_path
        self._base_dir = base_dir.resolve()
        self._mode = mode
        self._strip_comments = strip_comments
        self._filter = FileFilter(include=include_patterns, exclude=exclude_patterns, use_default_ignores=False)

    def run(self) -> None:
        entries = DiffParser().parse(self._diff_text)
        logger.info(f"Parsed {len(entries)} file(s) from diff")

        entries = [e for e in entries if self._filter.match(str(e.path).replace("\\", "/"))]
        logger.info(f"{len(entries)} file(s) after filtering")

        self._write_output(entries)
        logger.info(f"Output written to {self._output_path}")

    def _read_file_content(self, relative_path: Path) -> str | None:
        absolute = self._base_dir / relative_path
        text = read_file_with_encoding_fallback(absolute)
        if text is None:
            logger.warning(f"File not found on disk: {relative_path}")
            return None
        if self._strip_comments:
            text = CommentStripper.strip(text, relative_path.suffix)
        return text

    def _write_output(self, entries: list[DiffFileEntry]) -> None:
        needs_content = self._mode in (DiffOutputMode.CONTENT_ONLY, DiffOutputMode.DIFF_AND_CONTENT)

        with open(self._output_path, "w", encoding="utf-8") as f:
            label = {
                DiffOutputMode.DIFF_ONLY: "diff only",
                DiffOutputMode.CONTENT_ONLY: "content only",
                DiffOutputMode.DIFF_AND_CONTENT: "diff + content",
            }[self._mode]
            source = self._diff_source or "git"
            f.write(f"Diff aggregation ({label})\n")
            f.write(f"Files: {len(entries)}\n")
            f.write(f"Source: {source}\n\n")

            if needs_content:
                tree_str = generate_directory_tree([e.path for e in entries])
                if tree_str:
                    f.write("Directory structure:\n")
                    f.write(tree_str)
                    f.write("\n\n")

            for entry in entries:
                f.write(SEPARATOR + "\n")
                f.write(f"FILE: {entry.path}\n")
                if entry.commit_hash:
                    commit_line = entry.commit_hash
                    if entry.commit_message:
                        commit_line += f" {entry.commit_message}"
                    f.write(f"COMMIT: {commit_line}\n")
                f.write(SEPARATOR + "\n")

                if self._mode == DiffOutputMode.DIFF_ONLY:
                    f.write(entry.diff_content)
                    if not entry.diff_content.endswith("\n"):
                        f.write("\n")

                elif self._mode == DiffOutputMode.CONTENT_ONLY:
                    content = self._read_file_content(entry.path)
                    if content is not None:
                        f.write(content)
                        if not content.endswith("\n"):
                            f.write("\n")
                    else:
                        f.write("[file not found on disk]\n")

                elif self._mode == DiffOutputMode.DIFF_AND_CONTENT:
                    f.write(DIFF_SECTION + "\n")
                    f.write(entry.diff_content)
                    if not entry.diff_content.endswith("\n"):
                        f.write("\n")
                    f.write(CONTENT_SECTION + "\n")
                    content = self._read_file_content(entry.path)
                    if content is not None:
                        f.write(content)
                        if not content.endswith("\n"):
                            f.write("\n")
                    else:
                        f.write("[file not found on disk]\n")

                f.write("\n")
