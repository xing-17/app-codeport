import importlib
import json
import zipfile
from pathlib import Path

import pytest

from engine.pulumi.stack.testing import StackTestCase
from library.dl_pulumi.dl_aws.dl_lambda.runtime import get_latest_runtime

Stack = importlib.import_module("poc-pulumi-compute.module").Stack
_package = importlib.import_module("poc-pulumi-compute.components.package.infra")

_PREFIX = "dl-poc-pulumi-compute"


class TestPocComputeStack(StackTestCase):
    module = "poc-pulumi-compute"
    upstream_modules = ("poc-pulumi-bucket",)
    stack_references = {
        "organization/poc-pulumi-bucket/dl-prod-poc-pulumi-bucket-stack": {
            "bucket/poc-pulumi-bucket/name": "test-poc-pulumi-bucket",
            "bucket/poc-pulumi-bucket/arn": "arn:aws:s3:::test-poc-pulumi-bucket",
        }
    }

    @pytest.fixture(autouse=True)
    def _fake_wheels(self, monkeypatch, tmp_path: Path):
        # No network: tiny wheels stand in for what PackageStore would fetch
        def _fetch(py_version: str, platform: str, tag: str) -> list[Path]:
            _file = tmp_path / f"pandas-1.0-py{py_version}-{tag}.whl"
            with zipfile.ZipFile(_file, "w") as _zip:
                _zip.writestr("pandas/__init__.py", "")
            return [_file]

        monkeypatch.setattr(_package, "fetch_wheels", _fetch)

    def test_creates_two_functions_on_latest_runtime(self):
        self.build(Stack)
        for _n in (1, 2):
            _fn = self.resource(f"lambda/compute-{_n}", "aws:lambda/function:Function")
            assert _fn.inputs["name"] == f"{_PREFIX}-{_n}"
            assert _fn.inputs["runtime"] == get_latest_runtime()
            assert _fn.inputs["architectures"] == ["arm64"]
            assert len(_fn.inputs["layers"]) == 1

    def test_creates_two_glue_jobs(self):
        self.build(Stack)
        for _n in (1, 2):
            _job = self.resource(f"glue-job/job-{_n}", "aws:glue/job:Job")
            assert _job.inputs["name"] == f"{_PREFIX}-job-{_n}"
            assert "--additional-python-modules" in _job.inputs["defaultArguments"]

    def test_creates_two_state_machines(self):
        self.build(Stack)
        for _n in (1, 2):
            _sm = self.resource(f"sfn/states-{_n}", "aws:sfn/stateMachine:StateMachine")
            assert _sm.inputs["name"] == f"{_PREFIX}-states-{_n}"
            _states = json.loads(_sm.inputs["definition"])["States"]
            assert _states["Job"]["Parameters"]["JobName"] == f"{_PREFIX}-job-{_n}"

    def test_policies_have_no_wildcard_actions(self):
        self.build(Stack)
        for _r in self.resources_of("aws:iam/rolePolicy:RolePolicy"):
            for _s in json.loads(_r.inputs["policy"])["Statement"]:
                _actions = [_s["Action"]] if isinstance(_s["Action"], str) else _s["Action"]
                assert all("*" not in _a for _a in _actions), _r.name

    def test_lists_states_for_downstream(self):
        _stack = self.build(Stack)
        _states = self.resolve(_stack.outputs["states/list"])
        assert [_s["name"] for _s in _states] == [f"{_PREFIX}-states-1", f"{_PREFIX}-states-2"]
