import subprocess
from pathlib import Path


class GitError(Exception):
    pass


def run_git(*args: str, cwd: Path | None = None) -> str:
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        cwd=cwd,
        check=False,
    )
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def run_git_ok(*args: str, cwd: Path | None = None) -> str | None:
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        cwd=cwd,
        check=False,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def git_root(cwd: Path | None = None) -> Path | None:
    raw = run_git_ok("rev-parse", "--show-toplevel", cwd=cwd)
    if raw is None:
        return None
    return Path(raw.strip())


def is_git_repo(cwd: Path | None = None) -> bool:
    return git_root(cwd) is not None


def has_merge_in_progress(cwd: Path | None = None) -> bool:
    merge = run_git_ok("rev-parse", "MERGE_HEAD", cwd=cwd)
    if merge is not None:
        return True
    rebase = run_git_ok("rev-parse", "REBASE_HEAD", cwd=cwd)
    return rebase is not None
