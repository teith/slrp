import logging
import sys
from pathlib import Path

import click

from slrp.aggregator import CodeAggregator, parse_file_list_from_aggregation
from slrp.cli._logging import setup_logging
from slrp.config import load_config

logger = logging.getLogger(__name__)


@click.command("aggregate")
@click.argument(
    "paths",
    nargs=-1,
    required=False,
    type=click.Path(exists=True, file_okay=True, dir_okay=True, path_type=Path),
)
@click.option("-o", "--output", type=click.Path(path_type=Path), default=None, help="Output file path")
@click.option("-s", "--max-size", type=int, default=None, help="Max file size in bytes")
@click.option("--max-files", type=int, default=None, help="Maximum number of files to process")
@click.option("-i", "--include", multiple=True, help="Include patterns (can be used multiple times)")
@click.option("-e", "--exclude", multiple=True, help="Exclude patterns (can be used multiple times)")
@click.option("--no-default-ignores", is_flag=True, default=None, help="Don't use default ignore patterns")
@click.option("-w", "--workers", type=int, default=None, help="Number of parallel workers")
@click.option("--strip-comments", is_flag=True, default=None, help="Strip comments from source files")
@click.option("--stdout", "use_stdout", is_flag=True, help="Write to stdout instead of file")
@click.option("-v", "--verbose", is_flag=True, help="Verbose output")
def aggregate(
    paths: tuple[Path, ...],
    output: Path | None,
    max_size: int | None,
    max_files: int | None,
    include: tuple[str, ...],
    exclude: tuple[str, ...],
    no_default_ignores: bool | None,
    workers: int | None,
    strip_comments: bool | None,
    use_stdout: bool,
    verbose: bool,
) -> None:
    """
    Aggregate source code files from PATHS into a single file for LLM processing.

    When called without arguments, regenerates aggregation from existing output file.

    \b
    Examples:
        slrp /path/to/project
        slrp dir1/ dir2/ dir3/
        slrp . -o output.txt -i "*.py" -i "*.js"
        slrp src/ -e "test_*" -e "*_test.py"
        slrp . --stdout | pbcopy
        slrp  # Regenerate from existing output
    """
    setup_logging(verbose)
    cfg = load_config()
    acfg = cfg.aggregate

    output_path = output or Path(acfg.output)
    resolved_max_size = max_size if max_size is not None else acfg.max_file_size
    resolved_max_files = max_files if max_files is not None else acfg.max_files
    resolved_workers = workers if workers is not None else acfg.workers
    resolved_strip = strip_comments if strip_comments is not None else acfg.strip_comments
    resolved_no_default = no_default_ignores if no_default_ignores is not None else acfg.no_default_ignores

    all_include = set(include) if include else (set(acfg.include) if acfg.include else None)
    all_exclude = set(exclude) if exclude else (set(acfg.exclude) if acfg.exclude else None)

    if use_stdout:
        output_path = Path("/dev/stdout")

    if not paths:
        if acfg.paths_file:
            pf = Path(acfg.paths_file)
            if not pf.is_file():
                logger.error(f"Paths file not found: {acfg.paths_file}")
                sys.exit(1)
            config_paths = []
            for line in pf.read_text(encoding="utf-8").splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#"):
                    continue
                p = Path(stripped)
                if p.exists():
                    config_paths.append(p)
                else:
                    logger.warning(f"Path does not exist, skipping: {stripped}")
            if not config_paths:
                logger.error(f"No valid paths found in {acfg.paths_file}")
                sys.exit(1)
            paths = tuple(config_paths)
            logger.info(f"Using {len(paths)} path(s) from {acfg.paths_file}")
        else:
            real_output = output or Path(acfg.output)
            logger.info(f"No paths provided, regenerating from {real_output}")
            if not real_output.exists():
                logger.error(
                    f"Output file {real_output} does not exist. Please provide paths or set paths_file in config."
                )
                sys.exit(1)

            try:
                parsed_paths = parse_file_list_from_aggregation(real_output, Path.cwd().resolve())
                if not parsed_paths:
                    logger.error("No valid file paths found in aggregation file")
                    sys.exit(1)
                paths = tuple(parsed_paths)
                logger.info(f"Found {len(paths)} files to regenerate")
            except Exception as exc:
                logger.error(f"Failed to parse aggregation file: {exc}")
                sys.exit(1)

    aggregator = CodeAggregator(
        root_paths=list(paths),
        output_path=output_path,
        max_file_size=resolved_max_size,
        max_files=resolved_max_files,
        include_patterns=all_include,
        exclude_patterns=all_exclude,
        use_default_ignores=not resolved_no_default,
        workers=resolved_workers,
        strip_comments=resolved_strip,
    )

    try:
        aggregator.aggregate()
        if not use_stdout:
            logger.info(f"Successfully created {aggregator.output_path}")
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(1)
    except Exception as exc:
        logger.error(f"Failed: {exc}")
        sys.exit(1)
