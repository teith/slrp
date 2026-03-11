import logging
from pathlib import Path

import click

from slrp.backup import list_backups, restore_backup
from slrp.cli._logging import setup_logging

logger = logging.getLogger(__name__)


@click.command("rollback")
@click.argument("timestamp", required=False, default=None)
@click.option(
    "-b",
    "--base-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Project root directory (default: cwd)",
)
@click.option("--list", "list_all", is_flag=True, help="List available backups")
@click.option("--dry-run", is_flag=True, help="Show what would be restored without writing")
@click.option("-v", "--verbose", is_flag=True, help="Verbose output")
def rollback_cmd(
    timestamp: str | None,
    base_dir: Path | None,
    list_all: bool,
    dry_run: bool,
    verbose: bool,
) -> None:
    """
    Rollback a patch by restoring files from a backup.

    Without arguments, restores the most recent backup.

    \b
    Examples:
        slrp rollback
        slrp rollback --list
        slrp rollback 20250311T143022
        slrp rollback --dry-run
    """
    setup_logging(verbose)
    resolved_base = (base_dir or Path.cwd()).resolve()
    backups = list_backups(resolved_base)

    if list_all:
        if not backups:
            click.echo("No backups found.")
            return
        click.echo(f"Available backups ({len(backups)}):")
        for bp in backups:
            click.echo(f"  {bp.stem}")
        return

    if not backups:
        logger.error("No backups found in .slrp/backups/")
        raise SystemExit(1)

    if timestamp:
        matching = [bp for bp in backups if bp.stem == timestamp]
        if not matching:
            logger.error(f"Backup not found: {timestamp}")
            logger.info("Run 'slrp rollback --list' to see available backups")
            raise SystemExit(1)
        backup_path = matching[0]
    else:
        backup_path = backups[0]

    click.echo(f"Restoring from: {backup_path.stem}")
    restored = restore_backup(backup_path, resolved_base, dry_run=dry_run)

    if dry_run:
        click.echo(f"[dry-run] Would restore {restored} file(s)")
    else:
        click.echo(f"Restored {restored} file(s)")
