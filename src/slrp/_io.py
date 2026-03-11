from collections import defaultdict
from pathlib import Path

_ENCODING_FALLBACK = ("utf-8", "utf-8-sig", "latin-1", "cp1252", "ascii")


def read_file_with_encoding_fallback(path: Path) -> str | None:
    if not path.is_file():
        return None
    for enc in _ENCODING_FALLBACK:
        try:
            return path.read_text(encoding=enc)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return None


def generate_directory_tree(paths: list[Path | str]) -> str:
    tree: dict[str, list[str]] = defaultdict(list)
    for p in paths:
        parts = Path(p).parts
        for i in range(len(parts)):
            parent = "/".join(parts[:i]) if i > 0 else ""
            child = parts[i]
            if i < len(parts) - 1:
                child += "/"
            if child not in tree[parent]:
                tree[parent].append(child)

    def _build(prefix: str = "", parent: str = "") -> str:
        result: list[str] = []
        items = tree.get(parent, [])
        directories = sorted(item for item in items if item.endswith("/"))
        files = sorted(item for item in items if not item.endswith("/"))
        sorted_items = directories + files
        for i, item in enumerate(sorted_items):
            is_last = i == len(sorted_items) - 1
            connector = "\u2514\u2500\u2500 " if is_last else "\u251c\u2500\u2500 "
            result.append(f"{prefix}{connector}{item}")
            if item.endswith("/"):
                extension = "    " if is_last else "\u2502   "
                child_path = f"{parent}/{item[:-1]}" if parent else item[:-1]
                result.append(_build(prefix + extension, child_path))
        return "\n".join(filter(None, result))

    return _build()
