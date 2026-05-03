import argparse

from core.infrastructure.logging.logger import log


class DeleteArgsError(Exception):
    pass


class DeleteArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        log(f"{self.prog}: {message}")
        raise DeleteArgsError


def build_delete_action_parser(prog: str) -> argparse.ArgumentParser:
    return DeleteArgumentParser(
        prog=f"python -m cli.main {prog}",
        add_help=True,
    )


def add_yes_dry_run_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--dry-run", action="store_true")


def parse_delete_args(
    parser: argparse.ArgumentParser,
    args: list[str],
) -> argparse.Namespace | None:
    try:
        return parser.parse_args(args)
    except DeleteArgsError:
        return None
    except SystemExit:
        return None
