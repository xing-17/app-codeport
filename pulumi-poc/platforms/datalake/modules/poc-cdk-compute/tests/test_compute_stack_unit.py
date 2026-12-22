import importlib
import json
import zipfile
from pathlib import Path

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from library.dl_pulumi.dl_aws.dl_lambda.runtime import get_latest_runtime
from workspace import StackContext

# The module directory name has a hyphen, so it can only be imported by string, as the program does
Stack = importlib.import_module("poc-cdk-compute.module").Stack
_package = importlib.import_module("poc-cdk-compute.components.package.infra")

_PREFIX = "dl-poc-cdk-compute"


@pytest.fixture(scope="module")
def template(tmp_path_factory: pytest.TempPathFactory) -> Template:
    _dir: Path = tmp_path_factory.mktemp("wheels")

    # No network: tiny wheels stand in for what PackageStore would fetch
    def _fetch(py_version: str, platform: str, tag: str) -> list[Path]:
        _file = _dir / f"pandas-1.0-py{py_version}-{tag}.whl"
        with zipfile.ZipFile(_file, "w") as _zip:
            _zip.writestr("pandas/__init__.py", "")
        return [_file]

    _patch = pytest.MonkeyPatch()
    _patch.setattr(_package, "fetch_wheels", _fetch)
    # No AWS: the upstream stack is a dict
    _patch.setattr(
        "engine.cdk.stack.framework.fetch_outputs",
        lambda stack_name, region: {"BucketName": "test-poc-cdk-bucket"},
    )
    try:
        _context = StackContext.from_workspace("dl", "dev", "poc-cdk-compute")
        return Template.from_stack(Stack(cdk.App(), _context))
    finally:
        _patch.undo()


class TestPocCdkComputeStack:
    def test_creates_two_functions_on_latest_runtime(self, template: Template):
        # The BucketDeployment brings a third function of its own
        for _n in (1, 2):
            template.has_resource_properties(
                "AWS::Lambda::Function",
                {
                    "FunctionName": f"{_PREFIX}-{_n}",
                    "Runtime": get_latest_runtime(),
                    "Architectures": ["arm64"],
                    "Layers": [Match.any_value()],
                },
            )

    def test_creates_two_glue_jobs(self, template: Template):
        template.resource_count_is("AWS::Glue::Job", 2)
        for _n in (1, 2):
            template.has_resource_properties(
                "AWS::Glue::Job",
                {
                    "Name": f"{_PREFIX}-job-{_n}",
                    "DefaultArguments": Match.object_like(
                        {"--additional-python-modules": Match.string_like_regexp("^s3://")}
                    ),
                },
            )

    def test_glue_job_waits_for_the_files(self, template: Template):
        _job = next(iter(template.find_resources("AWS::Glue::Job").values()))
        assert any("GlueFiles" in _d for _d in _job["DependsOn"])

    def test_creates_two_state_machines(self, template: Template):
        template.resource_count_is("AWS::StepFunctions::StateMachine", 2)
        for _n in (1, 2):
            template.has_resource_properties(
                "AWS::StepFunctions::StateMachine",
                {"StateMachineName": f"{_PREFIX}-states-{_n}"},
            )

    def test_state_machine_runs_function_then_job(self, template: Template):
        _machine = next(
            _m
            for _m in template.find_resources("AWS::StepFunctions::StateMachine").values()
            if _m["Properties"]["StateMachineName"] == f"{_PREFIX}-states-1"
        )
        _definition = json.dumps(_machine["Properties"]["DefinitionString"])
        assert "glue:startJobRun.sync" in _definition
        assert f"{_PREFIX}-job-1" in _definition
        assert "States.Format('{}', $.rows)" in _definition

    def test_policies_have_no_wildcard_actions(self, template: Template):
        # The role of the BucketDeployment handler is CDK's own and has `s3:GetObject*`
        _policies = [
            *(
                _p["Properties"]["PolicyDocument"]
                for _id, _p in template.find_resources("AWS::IAM::Policy").items()
                if "BucketDeployment" not in _id
            ),
            *(
                _policy["PolicyDocument"]
                for _id, _r in template.find_resources("AWS::IAM::Role").items()
                if "BucketDeployment" not in _id
                for _policy in _r["Properties"].get("Policies", [])
            ),
        ]
        assert _policies
        for _doc in _policies:
            for _s in _doc["Statement"]:
                _actions = [_s["Action"]] if isinstance(_s["Action"], str) else _s["Action"]
                assert all("*" not in _a for _a in _actions), _s

    def test_lists_states_for_downstream(self, template: Template):
        _output = template.find_outputs("StatesList")["StatesList"]["Value"]
        _body = json.dumps(_output)
        assert f"{_PREFIX}-states-1" in _body
        assert f"{_PREFIX}-states-2" in _body
