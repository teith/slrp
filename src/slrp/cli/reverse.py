import logging
from pathlib import Path

import click

from slrp.cli._logging import setup_logging
from slrp.reverse import ReverseAggregator

logger = logging.getLogger(__name__)


@click.command("reverse")
@click.argument("aggregated_path", type=click.Path(exists=True, path_type=Path))
@click.option(
    "-b",
    "--base-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Output directory (default: cwd)",
)
@click.option("-i", "--include", multiple=True, help="Include patterns")
@click.option("-e", "--exclude", multiple=True, help="Exclude patterns")
@click.option("--dry-run", is_flag=True, help="Preview without writing files")
@click.option("-v", "--verbose", is_flag=True, help="Verbose output")
def reverse_cmd(
    aggregated_path: Path,
    base_dir: Path | None,
    include: tuple[str, ...],
    exclude: tuple[str, ...],
    dry_run: bool,
    verbose: bool,
) -> None:
    """
    Reverse an aggregation back into individual files.

    AGGREGATED_PATH is the aggregated file to reverse.

    \b
    Examples:
        slrp reverse code.txt
        slrp reverse code.txt -b output_dir/
        slrp reverse code.txt --dry-run
        slrp reverse code.txt -i "*.py"
    """
    setup_logging(verbose)
    resolved_base = (base_dir or Path.cwd()).resolve()

    reverser = ReverseAggregator(
        aggregated_path=aggregated_path,
        base_dir=resolved_base,
        dry_run=dry_run,
        include_patterns=set(include) if include else None,
        exclude_patterns=set(exclude) if exclude else None,
    )

    try:
        reverser.run()
    except SystemExit:
        raise
    except Exception as exc:
        logger.error(f"Failed: {exc}")
        raise SystemExit(1)
