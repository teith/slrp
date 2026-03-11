from dataclasses import dataclass, field
from enum import Enum, auto

import click


class PatchOp(Enum):
    EDIT = auto()
    CREATE = auto()
    DELETE = auto()
    RENAME = auto()


class MatchStrategy(Enum):
    EXACT = "exact"
    STRIP_TRAILING = "strip_trailing_whitespace"
    STRIP_BLANK_LINES = "strip_blank_lines"
    NORMALIZED = "whitespace_normalized"
    FUZZY = "fuzzy"
    NOT_FOUND = "not_found"


@dataclass
class FindReplaceBlock:
    find_text: str
    replace_text: str
    block_index: int = 0


@dataclass
class InsertBlock:
    anchor_text: str
    content: str
    before: bool = False
    block_index: int = 0


@dataclass
class FilePatch:
    path: str
    op: PatchOp
    blocks: list[FindReplaceBlock] = field(default_factory=list)
    inserts: list[InsertBlock] = field(default_factory=list)
    create_content: str | None = None
    rename_to: str | None = None


@dataclass
class MatchResult:
    strategy: MatchStrategy
    start_line: int = -1
    end_line: int = -1
    similarity: float = 1.0
    matched_text: str = ""
    ambiguous: bool = False
    match_count: int = 1
    best_candidate_text: str = ""
    best_candidate_similarity: float = 0.0
    best_candidate_start: int = -1
    best_candidate_end: int = -1


@dataclass
class BlockResult:
    success: bool
    match: MatchResult
    block_index: int
    error_message: str = ""
    suggestion: str = ""


@dataclass
class FileResult:
    path: str
    success: bool
    blocks: list[BlockResult] = field(default_factory=list)
    error_message: str = ""
    new_content: str | None = None
    overwrite_needed: bool = False


@dataclass
class PatchResult:
    success: bool
    files: list[FileResult] = field(default_factory=list)

    def format_report(self, *, color: bool = True) -> str:
        lines: list[str] = []
        total = len(self.files)
        ok = sum(1 for f in self.files if f.success)
        fail = total - ok

        summary = f"Patch result: {ok}/{total} files succeeded, {fail} failed"
        if color:
            summary = click.style(summary, fg="green" if fail == 0 else "red", bold=True)
        lines.append(summary)
        lines.append("")

        for fr in self.files:
            if fr.success:
                tag = click.style("[OK]", fg="green") if color else "[OK]"
            else:
                tag = click.style("[FAILED]", fg="red") if color else "[FAILED]"
            lines.append(f"  {tag} {fr.path}")

            if fr.error_message:
                lines.append(f"    Error: {fr.error_message}")
            if fr.overwrite_needed:
                warn = "WARNING: File exists -- overwrite required"
                lines.append(f"    {click.style(warn, fg='yellow') if color else warn}")

            for br in fr.blocks:
                if br.success:
                    btag = click.style("[OK]", fg="green") if color else "[OK]"
                else:
                    btag = click.style("[FAIL]", fg="red") if color else "[FAIL]"

                sim_str = f"similarity={br.match.similarity:.2f}"
                if color and br.match.similarity < 0.9:
                    sim_str = click.style(sim_str, fg="yellow")
                lines.append(f"    Block #{br.block_index}: {btag} matched via {br.match.strategy.value} ({sim_str})")
                if br.match.ambiguous:
                    warn = (
                        f"WARNING: FIND block matches "
                        f"{br.match.match_count} locations. "
                        f"Add more context to make it unique."
                    )
                    lines.append(f"      {click.style(warn, fg='yellow') if color else warn}")
                if br.error_message:
                    lines.append(f"      Error: {br.error_message}")
                if br.suggestion:
                    lines.append(f"      Suggestion:\n{br.suggestion}")

        return "\n".join(lines)
