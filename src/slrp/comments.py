import re
from dataclasses import dataclass


@dataclass(frozen=True)
class CommentSyntax:
    line_markers: tuple[str, ...] = ()
    block_markers: tuple[tuple[str, str], ...] = ()
    preserve_shebangs: bool = False


def _build_syntax_map() -> dict[str, CommentSyntax]:
    m: dict[str, CommentSyntax] = {}

    _hash = CommentSyntax(line_markers=("#",), preserve_shebangs=True)
    for ext in (
        ".py",
        ".pyi",
        ".sh",
        ".bash",
        ".zsh",
        ".fish",
        ".yaml",
        ".yml",
        ".rb",
        ".r",
        ".toml",
        ".cfg",
        ".ini",
        ".conf",
        ".pl",
        ".dockerfile",
    ):
        m[ext] = _hash

    _c_style = CommentSyntax(line_markers=("//",), block_markers=(("/*", "*/"),))
    for ext in (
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
        ".php",
    ):
        m[ext] = _c_style

    _html = CommentSyntax(block_markers=(("<!--", "-->"),))
    for ext in (".html", ".xml", ".vue", ".svelte"):
        m[ext] = _html

    _css = CommentSyntax(block_markers=(("/*", "*/"),))
    for ext in (".css", ".scss", ".less"):
        m[ext] = _css

    m[".sql"] = CommentSyntax(line_markers=("--",), block_markers=(("/*", "*/"),))

    return m


COMMENT_SYNTAX_MAP: dict[str, CommentSyntax] = _build_syntax_map()


class CommentStripper:
    @classmethod
    def strip(cls, content: str, extension: str) -> str:
        syntax = COMMENT_SYNTAX_MAP.get(extension.lower())
        if syntax is None:
            return content

        result = content
        for marker in syntax.line_markers:
            result = cls._remove_line_comments(result, marker, syntax.preserve_shebangs)
        for start, end in syntax.block_markers:
            result = cls._remove_block_comments(result, start, end)
        return cls._collapse_blank_lines(result)

    @staticmethod
    def _remove_line_comments(content: str, marker: str, preserve_shebangs: bool) -> str:
        lines: list[str] = []
        in_triple_quote: str | None = None

        for line in content.splitlines(keepends=True):
            raw = line.rstrip("\n\r")

            if in_triple_quote is not None:
                if in_triple_quote in raw:
                    in_triple_quote = None
                lines.append(line)
                continue

            for q in ('"""', "'''"):
                if q in raw and raw.count(q) % 2 == 1:
                    in_triple_quote = q
                    break

            if in_triple_quote is not None:
                lines.append(line)
                continue

            stripped = raw.lstrip()
            if stripped.startswith(marker):
                if preserve_shebangs and stripped.startswith("#!"):
                    lines.append(line)
                continue
            lines.append(line)
        return "".join(lines)

    @staticmethod
    def _remove_block_comments(content: str, start: str, end: str) -> str:
        result: list[str] = []
        i = 0
        start_len = len(start)
        end_len = len(end)
        while i < len(content):
            if content[i : i + start_len] == start:
                end_idx = content.find(end, i + start_len)
                if end_idx != -1:
                    i = end_idx + end_len
                    if i < len(content) and content[i] == "\n":
                        i += 1
                    continue
            result.append(content[i])
            i += 1
        return "".join(result)

    @staticmethod
    def _collapse_blank_lines(content: str) -> str:
        return re.sub(r"\n{3,}", "\n\n", content)
