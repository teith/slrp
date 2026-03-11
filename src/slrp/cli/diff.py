import logging
import sys
from pathlib import Path

import click

from slrp._git import GitError, run_git
from slrp.cli._logging import setup_logging
from slrp.config import load_config
from slrp.diff import DiffAggregator, DiffOutputMode

logger = logging.getLogger(__name__)

_MODE_MAP = {
    None: DiffOutputMode.DIFF_ONLY,
    "content": DiffOutputMode.CONTENT_ONLY,
    "add_content": DiffOutputMode.DIFF_AND_CONTENT,
    "diff_only": DiffOutputMode.DIFF_ONLY,
    "content_only": DiffOutputMode.CONTENT_ONLY,
    "diff_and_content": DiffOutputMode.DIFF_AND_CONTENT,
}


@click.command("diff")
@click.argument("git_refs", nargs=-1)
@click.option("-o", "--output", type=click.Path(path_type=Path), default=None, help="Output file path")
@click.option(
    "--file", "diff_file", type=click.Path(path_type=Path), default=None, help="Read diff from file instead of git"
)
@click.option("-i", "--include", multiple=True, help="Include patterns")
@click.option("-e", "--exclude", multiple=True, help="Exclude patterns")
@click.option("--content", "mode", flag_value="content", help="Output full file content instead of diff")
@click.option("--add-content", "mode", flag_value="add_content", help="Output diff followed by full file content")
@click.option("--strip-comments", is_flag=True, help="Strip comments from file content")
@click.option("-v", "--verbose", is_flag=True, help="Verbose output")
def diff_cmd(
    git_refs: tuple[str, ...],
    output: Path | None,
    diff_file: Path | None,
    include: tuple[str, ...],
    exclude: tuple[str, ...],
    mode: str | None,
    strip_comments: bool,
    verbose: bool,
) -> None:
    """
    Run git diff and aggregate changed files for LLM context.

    GIT_REFS are passed directly to git diff (branches, commits, ranges).
    Without arguments, shows unstaged changes (same as `git diff`).

    \b
    Examples:
        slrp diff
        slrp diff --staged
        slrp diff main..feature
        slrp diff HEAD~5
        slrp diff --file changes.diff
        slrp diff main --add-content -o review.txt
    """
    setup_logging(verbose)
    cfg = load_config()

    output_mode = _MODE_MAP.get(mode) or _MODE_MAP.get(cfg.diff.mode, DiffOutputMode.DIFF_ONLY)
    output_path = output or Path(cfg.diff.output)

    diff_text: str
    diff_source: str

    if diff_file is not None:
        if str(diff_file) == "-":
            diff_text = sys.stdin.read()
            diff_source = "stdin"
        else:
            resolved = diff_file.resolve()
            if not resolved.is_file():
                logger.error(f"Diff file not found: {diff_file}")
                sys.exit(1)
            diff_text = resolved.read_text(encoding="utf-8")
            diff_source = str(diff_file)
    else:
        try:
            diff_text = run_git("diff", *git_refs, cwd=Path.cwd())
            diff_source = f"git diff {' '.join(git_refs)}".strip()
        except GitError as exc:
            logger.error(str(exc))
            sys.exit(1)

    if not diff_text.strip():
        logger.info("No diff output (no changes)")
        return

    aggregator = DiffAggregator(
        diff_text=diff_text,
        diff_source=diff_source,
        output_path=output_path,
        base_dir=Path.cwd(),
        include_patterns=set(include) if include else None,
        exclude_patterns=set(exclude) if exclude else None,
        mode=output_mode,
        strip_comments=strip_comments,
    )

    try:
        aggregator.run()
        logger.info(f"Successfully created {output_path}")
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(1)
    except Exception as exc:
        logger.error(f"Failed: {exc}")
        sys.exit(1)
