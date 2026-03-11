import logging
import sys
from pathlib import Path

import click

from slrp.backup import create_backup, prune_backups
from slrp.cli._logging import setup_logging
from slrp.config import load_config
from slrp.patch.applier import PatchApplier
from slrp.patch.parser import PatchParser, extract_patch_from_llm_response, strip_markdown_fences

logger = logging.getLogger(__name__)


def _confirm(prompt: str) -> bool:
    try:
        resp = input(prompt).strip().lower()
    except EOFError:
        return False
    return resp in ("", "y", "yes")


@click.command("patch")
@click.argument("patch_path", type=click.Path(path_type=Path), required=False, default=None)
@click.option(
    "-b",
    "--base-dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Project root directory (default: cwd)",
)
@click.option("--dry-run", is_flag=True, help="Preview changes without writing to disk")
@click.option("-y", "--yes", is_flag=True, help="Skip confirmation, apply directly")
@click.option("--threshold", type=float, default=None, help="Fuzzy match similarity threshold (0.0-1.0)")
@click.option("--no-backup", is_flag=True, help="Skip backup before applying")
@click.option("--raw", is_flag=True, help="Treat input as raw patch (skip LLM response extraction)")
@click.option("-v", "--verbose", is_flag=True, help="Verbose output")
def patch_cmd(
    patch_path: Path | None,
    base_dir: Path | None,
    dry_run: bool,
    yes: bool,
    threshold: float | None,
    no_backup: bool,
    raw: bool,
    verbose: bool,
) -> None:
    """
    Apply an LLM-generated patch to the codebase (interactive by default).

    Default flow: dry-run preview -> confirm with Enter -> apply.

    PATCH_PATH is a file containing the LLM response with patches,
    or "-" for stdin. Without arguments, reads from the configured
    default input file (default: patch.txt).

    \b
    Examples:
        slrp patch
        slrp patch llm_response.txt
        slrp patch llm_response.txt -y
        slrp patch - < response.txt
        slrp patch response.txt --threshold 0.75
    """
    setup_logging(verbose)
    cfg = load_config()

    resolved_threshold = threshold if threshold is not None else cfg.patch.similarity_threshold
    do_backup = cfg.patch.backup and not no_backup and not dry_run

    if patch_path is None:
        patch_path = Path(cfg.patch.input)

    if str(patch_path) == "-":
        text = sys.stdin.read()
    else:
        resolved = patch_path.resolve()
        if not resolved.is_file():
            logger.error(f"Patch file not found: {patch_path}")
            sys.exit(1)
        text = resolved.read_text(encoding="utf-8")

    if not text.strip():
        logger.error("Empty input")
        sys.exit(1)

    text = strip_markdown_fences(text)
    if not raw:
        text = extract_patch_from_llm_response(text)

    parser = PatchParser()
    patches = parser.parse(text)

    if not patches:
        logger.error(
            "No patch blocks found in input.\n"
            "Expected blocks like:\n"
            "  ===== EDIT FILE: path/to/file.py =====\n"
            "  ----- FIND -----\n"
            "  ...\n"
            "  ----- REPLACE -----\n"
            "  ...\n"
            "  ----- END -----\n"
            "  ===== END EDIT ====="
        )
        sys.exit(1)

    resolved_base = (base_dir or Path.cwd()).resolve()
    logger.info(f"Applying {len(patches)} patch(es) to {resolved_base}")

    if yes:
        if do_backup:
            create_backup([p.path for p in patches], resolved_base)
            if cfg.patch.max_backups > 0:
                prune_backups(resolved_base, cfg.patch.max_backups)
        applier = PatchApplier(
            similarity_threshold=resolved_threshold,
            dry_run=False,
            allow_overwrite_paths={p.path for p in patches},
        )
        result = applier.apply(patches, resolved_base)
        click.echo(result.format_report())
        if result.success:
            logger.info("All patches applied successfully")
        else:
            logger.error("Some patches failed. See report above.")
            sys.exit(1)
        return

    dry_applier = PatchApplier(similarity_threshold=resolved_threshold, dry_run=True)
    preview = dry_applier.apply(patches, resolved_base)

    overwrite_paths: set[str] = set()
    for fr in preview.files:
        if fr.overwrite_needed:
            click.echo(f"  {fr.error_message}")
            if _confirm("  Overwrite? [Enter/n] "):
                overwrite_paths.add(fr.path)
            else:
                click.echo(f"  Skipping {fr.path}")

    click.echo(preview.format_report())

    ok_count = sum(1 for f in preview.files if f.success or f.path in overwrite_paths)
    fail_count = len(preview.files) - ok_count
    skip_paths = {f.path for f in preview.files if not f.success and f.path not in overwrite_paths}

    if dry_run:
        logger.info(f"[DRY RUN] {ok_count} would succeed, {fail_count} would fail")
        return

    if ok_count == 0:
        logger.error("All patches failed. Nothing to apply.")
        sys.exit(1)

    if fail_count == 0:
        prompt = f"\nAll {ok_count} patch(es) matched. Apply? [Enter/n] "
    else:
        prompt = f"\n{ok_count}/{len(preview.files)} OK, {fail_count} FAILED. Apply successful patches? [Enter/n] "

    if not _confirm(prompt):
        logger.info("Aborted.")
        sys.exit(0)

    if do_backup:
        create_backup([p.path for p in patches], resolved_base)
        if cfg.patch.max_backups > 0:
            prune_backups(resolved_base, cfg.patch.max_backups)

    applier = PatchApplier(
        similarity_threshold=resolved_threshold,
        dry_run=False,
        allow_overwrite_paths=overwrite_paths,
    )
    result = applier.apply(patches, resolved_base, skip_paths=skip_paths)

    applied = sum(1 for f in result.files if f.success)
    logger.info(f"Applied {applied}/{len(result.files)} patch(es) successfully")

    if not result.success:
        logger.error("Some patches failed during apply. See report above.")
        click.echo(result.format_report())
        sys.exit(1)
