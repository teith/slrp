import click


class DefaultGroup(click.Group):
    def parse_args(self, ctx: click.Context, args: list[str]) -> list[str]:
        if not args or (args[0] not in self.commands and args[0] not in ("--help", "-h")):
            args = ["aggregate", *args]
        return super().parse_args(ctx, args)


@click.group(cls=DefaultGroup)
def cli():
    """Aggregate source code files for LLM processing."""


from slrp.cli.aggregate import aggregate  # noqa: E402
from slrp.cli.conflicts import conflicts_cmd  # noqa: E402
from slrp.cli.diff import diff_cmd  # noqa: E402
from slrp.cli.init import init_cmd  # noqa: E402
from slrp.cli.patch import patch_cmd  # noqa: E402
from slrp.cli.reverse import reverse_cmd  # noqa: E402
from slrp.cli.rollback import rollback_cmd  # noqa: E402

cli.add_command(aggregate)
cli.add_command(conflicts_cmd)
cli.add_command(diff_cmd)
cli.add_command(init_cmd)
cli.add_command(patch_cmd)
cli.add_command(reverse_cmd)
cli.add_command(rollback_cmd)

main = cli
