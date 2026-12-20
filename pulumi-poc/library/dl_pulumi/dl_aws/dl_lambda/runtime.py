import re

from pulumi_aws.lambda_ import Runtime

_PYTHON_RUNTIME = re.compile(r"^python(\d+)\.(\d+)$")


def get_latest_runtime() -> str:
    """
    Newest Python Lambda runtime the installed `pulumi-aws` knows, e.g. `python3.14`.
    Upgrading `pulumi-aws` moves it, and the change shows up in `pulumi preview`.

    """
    _found: dict[tuple[int, int], str] = {}
    for _runtime in Runtime:
        _match = _PYTHON_RUNTIME.match(_runtime.value)
        if _match:
            _found[(int(_match[1]), int(_match[2]))] = _runtime.value
    return _found[max(_found)]
