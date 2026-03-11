import logging
from dataclasses import dataclass
from pathlib import Path

from slrp._constants import SEPARATOR
from slrp._git import GitError, run_git, run_git_ok
from slrp._io import read_file_with_encoding_fallback

logger = logging.getLogger(__name__)


@dataclass
class ConflictEntry:
    path: Path
    content: str
    ours_diff: str
    theirs_diff: str
    conflict_count: int


@dataclass
class MergeInfo:
    ours_ref: str
    theirs_ref: str
    merge_base: str
    ours_commits: list[str]
    theirs_commits: list[str]


def _get_theirs_ref(cwd: Path) -> str:
    for ref in ("MERGE_HEAD", "REBASE_HEAD"):
        raw = run_git_ok("rev-parse", ref, cwd=cwd)
        if raw is not None:
            return raw.strip()
    raise GitError("No active merge or rebase found")


def get_merge_info(cwd: Path) -> MergeInfo:
    ours_ref = run_git("rev-parse", "--abbrev-ref", "HEAD", cwd=cwd).strip()
    theirs_full = _get_theirs_ref(cwd)
    theirs_short = theirs_full[:12]

    theirs_name = run_git_ok("name-rev", "--name-only", theirs_full, cwd=cwd)
    theirs_display = theirs_short
    if theirs_name and theirs_name.strip() not in ("undefined", ""):
        theirs_display = theirs_name.strip()

    merge_base = ""
    mb_raw = run_git_ok("merge-base", "HEAD", theirs_full, cwd=cwd)
    if mb_raw:
        merge_base = mb_raw.strip()[:12]

    ours_commits: list[str] = []
    theirs_commits: list[str] = []
    if merge_base:
        ours_log = run_git_ok("log", "--oneline", f"{merge_base}..HEAD", cwd=cwd)
        if ours_log:
            ours_commits = [ln for ln in ours_log.strip().splitlines() if ln.strip()]
        theirs_log = run_git_ok("log", "--oneline", f"{merge_base}..{theirs_full}", cwd=cwd)
        if theirs_log:
            theirs_commits = [ln for ln in theirs_log.strip().splitlines() if ln.strip()]

    return MergeInfo(
        ours_ref=ours_ref,
        theirs_ref=theirs_display,
        merge_base=merge_base,
        ours_commits=ours_commits,
        theirs_commits=theirs_commits,
    )


def get_conflicted_files(cwd: Path) -> list[Path]:
    output = run_git("diff", "--name-only", "--diff-filter=U", cwd=cwd)
    return [Path(line) for line in output.strip().splitlines() if line.strip()]


def _count_markers(content: str) -> int:
    return content.count("<" * 7)


def build_conflict_entry(path: Path, merge_info: MergeInfo, cwd: Path) -> ConflictEntry | None:
    absolute = cwd / path
    content = read_file_with_encoding_fallback(absolute)
    if content is None:
        logger.warning(f"Cannot read conflicted file: {path}")
        return None

    ours_diff = ""
    theirs_diff = ""
    if merge_info.merge_base:
        ours_raw = run_git_ok("diff", merge_info.merge_base, "HEAD", "--", str(path), cwd=cwd)
        if ours_raw:
            ours_diff = ours_raw

        theirs_ref = run_git_ok("rev-parse", "MERGE_HEAD", cwd=cwd)
        if theirs_ref is None:
            theirs_ref = run_git_ok("rev-parse", "REBASE_HEAD", cwd=cwd)
        if theirs_ref:
            raw = run_git_ok("diff", merge_info.merge_base, theirs_ref.strip(), "--", str(path), cwd=cwd)
            if raw:
                theirs_diff = raw

    return ConflictEntry(
        path=path,
        content=content,
        ours_diff=ours_diff,
        theirs_diff=theirs_diff,
        conflict_count=_count_markers(content),
    )


class ConflictAggregator:
    def __init__(self, output_path: Path, cwd: Path | None = None):
        self._output_path = output_path
        self._cwd = (cwd or Path.cwd()).resolve()

    def run(self) -> None:
        merge_info = get_merge_info(self._cwd)
        paths = get_conflicted_files(self._cwd)

        if not paths:
            logger.error("No conflicted files found")
            raise SystemExit(1)

        logger.info(f"Found {len(paths)} conflicted file(s)")

        entries: list[ConflictEntry] = []
        for path in paths:
            entry = build_conflict_entry(path, merge_info, self._cwd)
            if entry is not None:
                entries.append(entry)

        self._write_output(entries, merge_info)
        logger.info(f"Conflicts written to {self._output_path}")

    def _write_output(self, entries: list[ConflictEntry], info: MergeInfo) -> None:
        total_conflicts = sum(e.conflict_count for e in entries)

        with open(self._output_path, "w", encoding="utf-8") as f:
            f.write("Merge conflict resolution\n")
            f.write(f"Ours: {info.ours_ref}\n")
            f.write(f"Theirs: {info.theirs_ref}\n")
            f.write(f"Files with conflicts: {len(entries)}\n")
            f.write(f"Total conflict markers: {total_conflicts}\n\n")

            if info.ours_commits:
                f.write("--- OURS COMMITS ---\n")
                f.writelines(f"{line}\n" for line in info.ours_commits)
                f.write("\n")

            if info.theirs_commits:
                f.write("--- THEIRS COMMITS ---\n")
                f.writelines(f"{line}\n" for line in info.theirs_commits)
                f.write("\n")

            for entry in entries:
                f.write(SEPARATOR + "\n")
                f.write(f"FILE: {entry.path} ({entry.conflict_count} conflicts)\n")
                f.write(SEPARATOR + "\n")
                f.write(entry.content)
                if not entry.content.endswith("\n"):
                    f.write("\n")
                f.write("\n")

                if entry.ours_diff:
                    f.write("--- OURS DIFF (from merge-base) ---\n")
                    f.write(entry.ours_diff)
                    if not entry.ours_diff.endswith("\n"):
                        f.write("\n")
                    f.write("\n")

                if entry.theirs_diff:
                    f.write("--- THEIRS DIFF (from merge-base) ---\n")
                    f.write(entry.theirs_diff)
                    if not entry.theirs_diff.endswith("\n"):
                        f.write("\n")
                    f.write("\n")
