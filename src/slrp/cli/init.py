import logging
from pathlib import Path

import click

from slrp.cli._logging import setup_logging

logger = logging.getLogger(__name__)

_DEFAULT_CONFIG = """\
# slrp.toml

[aggregate]
# paths_file = "paths.txt"
# output = "code.txt"
# max_file_size = 10_485_760
# max_files = 10_000
# workers = 4
# strip_comments = false
# exclude = []
# include = []
# no_default_ignores = false

[diff]
# output = "diff.txt"
# mode = "diff_only"  # diff_only | content_only | diff_and_content
# strip_comments = false

[conflicts]
# output = "conflicts.txt"

[patch]
# input = "patch.txt"
# similarity_threshold = 0.82
# backup = true
# max_backups = 0  # 0 = unlimited
"""


@click.command("init")
@click.option("-v", "--verbose", is_flag=True, help="Verbose output")
def init_cmd(verbose: bool) -> None:
    """
    Create a slrp.toml config file with default settings.

    \b
    Examples:
        slrp init
    """
    setup_logging(verbose)
    target = Path("slrp.toml")

    if target.exists():
        logger.error(f"{target} already exists")
        raise SystemExit(1)

    target.write_text(_DEFAULT_CONFIG, encoding="utf-8")
    click.echo(f"Created {target}")
