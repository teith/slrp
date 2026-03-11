import logging
from pathlib import Path

import click

from slrp.cli._logging import setup_logging
from slrp.config import load_config
from slrp.conflicts import ConflictAggregator

logger = logging.getLogger(__name__)


@click.command("conflicts")
@click.option("-o", "--output", type=click.Path(path_type=Path), default=None, help="Output file path")
@click.option("-v", "--verbose", is_flag=True, help="Verbose output")
def conflicts_cmd(output: Path | None, verbose: bool) -> None:
    """
    Aggregate merge conflict context for LLM resolution.

    Collects conflicted files with their content (including conflict markers),
    diffs from both sides relative to merge-base, and commit history.

    \b
    Examples:
        git merge feature && slrp conflicts
        slrp conflicts -o my_conflicts.txt
    """
    setup_logging(verbose)
    cfg = load_config()
    output_path = output or Path(cfg.conflicts.output)

    aggregator = ConflictAggregator(output_path=output_path)
    try:
        aggregator.run()
    except SystemExit:
        raise
    except Exception as exc:
        logger.error(f"Failed: {exc}")
        raise SystemExit(1)
