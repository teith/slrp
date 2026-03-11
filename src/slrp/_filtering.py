from pathspec import PathSpec

from slrp._constants import DEFAULT_IGNORE_PATTERNS


class FileFilter:
    def __init__(
        self,
        *,
        include: set[str] | None = None,
        exclude: set[str] | None = None,
        use_default_ignores: bool = True,
    ):
        all_exclude = set(exclude) if exclude else set()
        if use_default_ignores:
            all_exclude |= DEFAULT_IGNORE_PATTERNS

        self._include = PathSpec.from_lines("gitignore", sorted(include)) if include else None
        self._exclude = PathSpec.from_lines("gitignore", sorted(all_exclude)) if all_exclude else None

    def match(self, path: str) -> bool:
        normalized = path.replace("\\", "/")
        if self._exclude and self._exclude.match_file(normalized):
            return False
        if self._include and not self._include.match_file(normalized):
            return False
        return True
