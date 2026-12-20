import re

from pulumi_aws.lambda_ import Runtime

from library.dl_pulumi.dl_aws.dl_lambda.runtime import get_latest_runtime


def test_latest_runtime_is_python():
    assert re.fullmatch(r"python3\.\d+", get_latest_runtime())


def test_latest_runtime_is_the_highest_known():
    _minors = [
        int(r.value.split(".")[1]) for r in Runtime if re.fullmatch(r"python3\.\d+", r.value)
    ]
    assert get_latest_runtime() == f"python3.{max(_minors)}"
