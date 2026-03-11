from __future__ import annotations

import logging
import mimetypes
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from slrp._constants import CHUNK_SIZE, DEFAULT_MAX_FILE_SIZE, DEFAULT_MAX_FILES, SEPARATOR
from slrp._filtering import FileFilter
from slrp._io import generate_directory_tree, read_file_with_encoding_fallback
from slrp.comments import CommentStripper

logger = logging.getLogger(__name__)

_TEXT_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".pyi",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".java",
        ".c",
        ".cpp",
        ".h",
        ".hpp",
        ".cs",
        ".go",
        ".rs",
        ".swift",
        ".kt",
        ".scala",
        ".html",
        ".css",
        ".scss",
        ".sass",
        ".xml",
        ".json",
        ".yaml",
        ".yml",
        ".md",
        ".rst",
        ".txt",
        ".ini",
        ".cfg",
        ".conf",
        ".toml",
        ".sh",
        ".bash",
        ".zsh",
        ".fish",
        ".ps1",
        ".bat",
        ".cmd",
        ".r",
        ".R",
        ".sql",
        ".dockerfile",
        ".makefile",
        ".cmake",
        ".vue",
        ".svelte",
        ".lua",
        ".ex",
        ".exs",
        ".zig",
        ".nim",
        ".pl",
        ".rb",
        ".v",
        ".d",
        ".m",
        ".mm",
    }
)


class FileType(Enum):
    TEXT = auto()
    BINARY = auto()


@dataclass
class FileNode:
    path: Path
    relative_path: Path
    size: int
    type: FileType
    content: str | None = None


def detect_file_type(path: Path) -> FileType:
    mime, _ = mimetypes.guess_type(str(path))
    if mime and mime.startswith("text"):
        return FileType.TEXT

    if path.suffix.lower() in _TEXT_EXTENSIONS:
        return FileType.TEXT

    try:
        with open(path, "rb") as f:
            chunk = f.read(CHUNK_SIZE)
            if b"\x00" in chunk:
                return FileType.BINARY
            chunk.decode("utf-8")
            return FileType.TEXT
    except (UnicodeDecodeError, OSError):
        return FileType.BINARY


def parse_file_list_from_aggregation(path: Path, base_dir: Path) -> list[Path]:
    paths: list[Path] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if (stripped := line.strip()).startswith("FILE: "):
                file_path = base_dir / stripped[6:]
                if file_path.exists():
                    paths.append(file_path)
                else:
                    logger.warning(f"File from aggregation no longer exists: {stripped[6:]}")
    return paths


def _format_size(size: int) -> str:
    size_f = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if size_f < 1024.0:
            return f"{size_f:.1f} {unit}"
        size_f /= 1024.0
    return f"{size_f:.1f} TB"


class CodeAggregator:
    def __init__(
        self,
        root_paths: list[Path],
        output_path: Path | None = None,
        *,
        max_file_size: int = DEFAULT_MAX_FILE_SIZE,
        max_files: int = DEFAULT_MAX_FILES,
        include_patterns: set[str] | None = None,
        exclude_patterns: set[str] | None = None,
        use_default_ignores: bool = True,
        workers: int = 4,
        strip_comments: bool = False,
    ):
        self._root_paths = [p.resolve() for p in root_paths]
        self._base_dir = Path.cwd().resolve()
        self.output_path = output_path or Path("code.txt")
        self._max_file_size = max_file_size
        self._max_files = max_files
        self._workers = workers
        self._strip_comments = strip_comments
        self._filter = FileFilter(
            include=include_patterns,
            exclude=exclude_patterns,
            use_default_ignores=use_default_ignores,
        )

    def aggregate(self) -> None:
        logger.info(f"Starting aggregation of: {', '.join(str(p) for p in self._root_paths)}")

        files, skipped = self._collect_files()
        logger.info(f"Found {len(files)} files to process ({skipped} skipped)")

        nodes = self._process_files(files)
        self._write_output(nodes)

        total_size = sum(n.size for n in nodes)
        logger.info("=" * 50)
        logger.info("Aggregation Summary:")
        logger.info(f"  Total files found: {len(files) + skipped}")
        logger.info(f"  Files processed: {len(nodes)}")
        logger.info(f"  Files skipped: {skipped}")
        logger.info(f"  Total size: {_format_size(total_size)}")
        logger.info(f"  Output file: {self.output_path}")
        logger.info("=" * 50)

    def _collect_files(self) -> tuple[list[Path], int]:
        files: list[Path] = []
        seen: set[Path] = set()
        skipped = 0

        for root_path in self._root_paths:
            items = [root_path] if root_path.is_file() else root_path.rglob("*")

            for item in items:
                if not item.is_file() or item in seen:
                    continue
                seen.add(item)

                relative = self._relative_path(item)
                relative_str = str(relative).replace("\\", "/")

                if not self._filter.match(relative_str):
                    continue

                try:
                    size = item.stat().st_size
                except OSError as exc:
                    logger.warning(f"Cannot stat file {relative}: {exc}")
                    continue

                if size > self._max_file_size:
                    logger.debug(f"Skipping large file: {relative} ({size:,} bytes)")
                    skipped += 1
                    continue

                files.append(item)
                if len(files) >= self._max_files:
                    logger.warning(f"Reached maximum file limit: {self._max_files}")
                    break

            if len(files) >= self._max_files:
                break

        return files, skipped

    def _process_files(self, files: list[Path]) -> list[FileNode]:
        nodes: list[FileNode] = []
        total = len(files)

        with ThreadPoolExecutor(max_workers=self._workers) as pool:
            futures = [pool.submit(self._process_file, f) for f in files]
            for i, future in enumerate(as_completed(futures), 1):
                node = future.result()
                if node is not None:
                    nodes.append(node)
                if i % 200 == 0:
                    logger.info(f"Progress: {i}/{total}")

        nodes.sort(key=lambda n: n.relative_path)
        return nodes

    def _process_file(self, path: Path) -> FileNode | None:
        try:
            relative = self._relative_path(path)
            size = path.stat().st_size
            file_type = detect_file_type(path)

            content: str | None = None
            if file_type == FileType.TEXT:
                content = read_file_with_encoding_fallback(path)
                if content is not None and self._strip_comments:
                    content = CommentStripper.strip(content, path.suffix)

            return FileNode(path=path, relative_path=relative, size=size, type=file_type, content=content)
        except Exception as exc:
            logger.debug(f"Error processing {path}: {exc}")
            return None

    def _relative_path(self, path: Path) -> Path:
        try:
            return path.relative_to(self._base_dir)
        except ValueError:
            for root in self._root_paths:
                try:
                    return path.relative_to(root)
                except ValueError:
                    continue
            return path.relative_to(path.parent)

    def _write_output(self, nodes: list[FileNode]) -> None:
        logger.info(f"Writing output to: {self.output_path}")
        total_size = sum(n.size for n in nodes)

        with open(self.output_path, "w", encoding="utf-8") as f:
            f.write(f"Directories: {', '.join(p.name for p in self._root_paths)}\n")
            f.write(f"Total files: {len(nodes)}\n")
            f.write(f"Total size: {_format_size(total_size)}\n")

            total_chars = sum(len(n.content) for n in nodes if n.content)
            if total_chars:
                f.write(f"Estimated tokens: {total_chars // 4:,}\n")

            f.write("\n")
            f.write("Directory structure:\n")
            f.write(self._generate_tree(nodes))
            f.write("\n\n")

            for node in nodes:
                if node.type == FileType.TEXT and node.content:
                    f.write(SEPARATOR + "\n")
                    f.write(f"FILE: {node.relative_path}\n")
                    f.write(SEPARATOR + "\n")
                    f.write(node.content)
                    if not node.content.endswith("\n"):
                        f.write("\n")
                    f.write("\n\n")

    def _generate_tree(self, nodes: list[FileNode]) -> str:
        tree_body = generate_directory_tree([n.relative_path for n in nodes])
        root_line = f"\u2514\u2500\u2500 {self._base_dir.name}/\n"
        if tree_body:
            return root_line + "    " + tree_body.replace("\n", "\n    ")
        return root_line
