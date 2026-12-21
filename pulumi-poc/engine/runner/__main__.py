from __future__ import annotations

import argparse
import sys

from engine.pulumi.bootstrap import BootstrapError
from workspace import NodeError

from . import RunnerError, StackPlan


def main(argv: list[str] | None = None) -> int:
    """
    `python -m engine.runner -P <platform> -A <account> -M <module> [--upstream] [--downstream] <action> [options]`

    Runs a `StackAction` (deploy, preview, diff, destroy, refresh, outputs) with the engine
    (Pulumi, CDK) of the module on the stack of the module in the account, and with
    `--upstream` / `--downstream` also on the stacks of the modules it depends on / that
    depend on it. Both flags must come before the action. Status goes to stderr; stdout
    carries only what the engine prints.

    """
    _parser = argparse.ArgumentParser(prog="engine.runner")
    _parser.add_argument(
        "-P",
        "--platform",
        required=True,
        help="code in platform.yml",
    )
    _parser.add_argument(
        "-A",
        "--account",
        required=True,
        help="code in account.yml",
    )
    _parser.add_argument(
        "-M",
        "--module",
        required=True,
        help="code in module.yml",
    )
    _parser.add_argument(
        "--upstream",
        action="store_true",
        help="also run on all upstream modules (deploy, destroy, preview, diff, refresh)",
    )
    _parser.add_argument(
        "--downstream",
        action="store_true",
        help="also run on all downstream modules (deploy, destroy, preview, diff, refresh)",
    )
    _parser.add_argument(
        "engine_args",
        nargs=argparse.REMAINDER,
        help="the action and its options, e.g. deploy --yes",
    )
    _args = _parser.parse_args(argv)

    # `make` passes unset variables as empty strings
    if not (_args.platform and _args.account and _args.module and _args.engine_args):
        _parser.error("P, A, M and an action are all required")

    try:
        return StackPlan(
            _args.platform,
            _args.account,
            _args.module,
            _args.engine_args,
            upstream=_args.upstream,
            downstream=_args.downstream,
        ).run()
    except (BootstrapError, NodeError, RunnerError) as e:
        print(f"run failed: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
