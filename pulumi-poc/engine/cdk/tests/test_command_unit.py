from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from botocore.exceptions import ClientError

from engine._test._fakes import FakeWorkspace
from engine.cdk import CdkCommand, CdkError
from engine.cdk import command as command_module
from engine.runner import RunnerError, StackAction
from workspace import NotFoundError, StackCoord

ACCOUNT_ID = "123456789012"  # the account of the fake workspace


def _command(module: str = "storage", **names: str) -> CdkCommand:
    _workspace = FakeWorkspace(stack_names=names or None)
    return CdkCommand("dl", "prod", module, workspace=_workspace)  # type: ignore[arg-type]


@pytest.fixture
def command() -> CdkCommand:
    return _command()


class _Sts:
    def __init__(self, account: str = ACCOUNT_ID, error: Exception | None = None) -> None:
        self._account = account
        self._error = error

    def get_caller_identity(self) -> dict[str, str]:
        if self._error:
            raise self._error
        return {"Account": self._account}


@pytest.fixture
def sts(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    _state: dict[str, Any] = {"sts": _Sts()}
    monkeypatch.setattr(
        command_module.boto3, "client", lambda name, **_: _state["sts"] if name == "sts" else None
    )
    return _state


@pytest.fixture
def module_dir(command: CdkCommand, tmp_path: Path) -> Path:
    _dir = tmp_path / "app" / "modules" / "storage"
    _dir.mkdir(parents=True)
    (_dir / "app.py").write_text("", encoding="utf-8")
    command.cwd = _dir
    return _dir


class TestResolve:
    def test_engine_and_actions(self):
        assert CdkCommand.engine == "cdk"
        assert CdkCommand.actions == frozenset(StackAction) - {StackAction.REFRESH}

    def test_resolves_the_stack(self, command: CdkCommand):
        assert command.coord == StackCoord(platform="dl", account="prod", module="storage")
        assert command.cwd == Path("/app/modules/storage")
        assert command.account_id == ACCOUNT_ID
        assert command.region == "ap-southeast-2"

    def test_stack_name_defaults_to_the_stackname(self, command: CdkCommand):
        assert command.stack_name == "dl-prod-storage-stack"

    def test_stack_name_comes_from_the_module(self):
        _command_ = _command(storage="legacy-{module}-{account}")
        assert _command_.stack_name == "legacy-storage-prod"

    def test_invalid_stack_name_raises(self):
        with pytest.raises(CdkError, match="not valid"):
            _command(storage="1-{module}")

    @pytest.mark.parametrize(("account", "module"), [("x", "storage"), ("prod", "x")])
    def test_unknown_code_raises(self, account: str, module: str):
        with pytest.raises(NotFoundError):
            CdkCommand("dl", account, module, workspace=FakeWorkspace())  # type: ignore[arg-type]

    def test_error_is_a_runner_error(self):
        assert issubclass(CdkError, RunnerError)


class TestEnv:
    def test_carries_the_codes_of_the_stack(self, command: CdkCommand):
        _env = command.env
        assert (_env["DL_PLATFORM"], _env["DL_ACCOUNT"], _env["DL_MODULE"]) == (
            "dl",
            "prod",
            "storage",
        )

    def test_account_and_region_override_the_inherited_ones(
        self, command: CdkCommand, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv("CDK_DEFAULT_ACCOUNT", "999999999999")
        monkeypatch.setenv("AWS_REGION", "us-east-1")
        _env = command.env
        assert _env["CDK_DEFAULT_ACCOUNT"] == ACCOUNT_ID
        assert _env["CDK_DEFAULT_REGION"] == "ap-southeast-2"
        assert _env["AWS_REGION"] == "ap-southeast-2"
        assert _env["AWS_DEFAULT_REGION"] == "ap-southeast-2"

    def test_keeps_the_rest_of_the_environment(
        self, command: CdkCommand, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv("AWS_PROFILE", "dev")
        assert command.env["AWS_PROFILE"] == "dev"


class TestArgv:
    def test_deploy(self, command: CdkCommand):
        _argv = command.argv(["deploy"])
        assert _argv[:3] == ["cdk", "deploy", "dl-prod-storage-stack"]
        assert _argv[3] == "--app"
        assert shlex.split(_argv[4]) == [sys.executable, "/app/modules/storage/app.py"]
        assert len(_argv) == 5

    def test_cdk_json_decides_the_app(self, command: CdkCommand, tmp_path: Path):
        (tmp_path / "cdk.json").write_text("{}", encoding="utf-8")
        command.cwd = tmp_path
        assert command.argv(["deploy"]) == ["cdk", "deploy", "dl-prod-storage-stack"]

    def test_custom_stack_name_is_the_selector(self):
        assert _command(storage="storage-app-stack").argv(["deploy"])[2] == "storage-app-stack"

    @pytest.mark.parametrize(
        ("action", "word"),
        [("deploy", "deploy"), ("preview", "diff"), ("diff", "diff"), ("destroy", "destroy")],
    )
    def test_action_becomes_a_cdk_command(self, command: CdkCommand, action: str, word: str):
        assert command.argv([action])[1] == word

    @pytest.mark.parametrize("action", ["preview", "diff"])
    def test_a_diff_does_not_fail(self, command: CdkCommand, action: str):
        assert "--no-fail" in command.argv([action])

    @pytest.mark.parametrize("action", ["deploy", "destroy"])
    def test_other_actions_have_no_diff_flag(self, command: CdkCommand, action: str):
        assert "--no-fail" not in command.argv([action])

    @pytest.mark.parametrize("action", ["deploy", "destroy"])
    def test_yes_is_passed_on(self, command: CdkCommand, action: str):
        assert command.argv([action, "--yes"])[-1] == "--yes"

    def test_other_options_are_passed_on(self, command: CdkCommand):
        assert command.argv(["diff", "--strict"])[-1] == "--strict"

    def test_executable(self, command: CdkCommand):
        assert command.argv(["deploy"], executable="/x/cdk")[0] == "/x/cdk"

    def test_outputs_is_not_a_cli_command(self, command: CdkCommand):
        with pytest.raises(CdkError, match="not run by the cdk CLI"):
            command.argv(["outputs"])

    def test_refresh_has_no_command(self, command: CdkCommand):
        with pytest.raises(CdkError, match="not run by the cdk CLI"):
            command.argv(["refresh"])

    @pytest.mark.parametrize("args", [[], ["synth"], ["up"]])
    def test_unknown_action_raises(self, command: CdkCommand, args: list[str]):
        with pytest.raises(RunnerError, match="Unknown action"):
            command.argv(args)


class TestRun:
    @pytest.fixture(autouse=True)
    def _cdk(self, monkeypatch: pytest.MonkeyPatch):
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

        def _run(argv: list[str], **kwargs: Any) -> Any:
            self.calls.append((argv, kwargs))
            return SimpleNamespace(returncode=3)

        monkeypatch.setattr(command_module.shutil, "which", lambda _: "/bin/cdk")
        monkeypatch.setattr(command_module.subprocess, "run", _run)

    def test_returns_the_exit_code(self, command: CdkCommand, module_dir: Path, sts: dict):
        assert command.run(["deploy", "--yes"]) == 3
        _argv, _kwargs = self.calls[0]
        assert _argv == command.argv(["deploy", "--yes"], executable="/bin/cdk")
        assert _kwargs["cwd"] == module_dir
        assert _kwargs["env"]["DL_MODULE"] == "storage"

    def test_the_cdk_of_the_app_wins_over_the_one_on_path(
        self, command: CdkCommand, module_dir: Path, sts: dict
    ):
        _local = module_dir.parents[1] / "node_modules" / ".bin" / "cdk"
        _local.parent.mkdir(parents=True)
        _local.write_text("", encoding="utf-8")
        command.run(["diff"])
        assert self.calls[0][0][0] == str(_local)

    def test_missing_executable_raises(
        self,
        command: CdkCommand,
        module_dir: Path,
        sts: dict,
        monkeypatch: pytest.MonkeyPatch,
    ):
        monkeypatch.setattr(command_module.shutil, "which", lambda _: None)
        with pytest.raises(CdkError, match="npm ci"):
            command.run(["deploy"])
        assert self.calls == []

    def test_missing_app_raises(self, command: CdkCommand, module_dir: Path, sts: dict):
        (module_dir / "app.py").unlink()
        with pytest.raises(CdkError, match="neither cdk.json nor app.py"):
            command.run(["deploy"])
        assert self.calls == []

    def test_cdk_json_alone_is_an_app(self, command: CdkCommand, module_dir: Path, sts: dict):
        (module_dir / "app.py").unlink()
        (module_dir / "cdk.json").write_text("{}", encoding="utf-8")
        assert command.run(["deploy"]) == 3
        assert "--app" not in self.calls[0][0]

    def test_runs_in_the_conda_environment_of_the_module(
        self, command: CdkCommand, module_dir: Path, sts: dict, monkeypatch: pytest.MonkeyPatch
    ):
        (module_dir / "environment.yml").write_text("name: dlcloud-storage\n", encoding="utf-8")
        monkeypatch.setenv("CONDA_DEFAULT_ENV", "dlcloud-storage")
        assert command.run(["deploy"]) == 3

    @pytest.mark.parametrize("active", [None, "base", "dlcloud-other"])
    def test_another_environment_raises(
        self,
        command: CdkCommand,
        module_dir: Path,
        sts: dict,
        monkeypatch: pytest.MonkeyPatch,
        active: str | None,
    ):
        (module_dir / "environment.yml").write_text("name: dlcloud-storage\n", encoding="utf-8")
        if active is None:
            monkeypatch.delenv("CONDA_DEFAULT_ENV", raising=False)
        else:
            monkeypatch.setenv("CONDA_DEFAULT_ENV", active)
        with pytest.raises(CdkError, match="conda environment 'dlcloud-storage'"):
            command.run(["deploy"])
        assert self.calls == []

    def test_outputs_do_not_need_the_environment(
        self, command: CdkCommand, module_dir: Path, sts: dict, monkeypatch: pytest.MonkeyPatch
    ):
        (module_dir / "environment.yml").write_text("name: dlcloud-storage\n", encoding="utf-8")
        monkeypatch.setattr(command_module, "fetch_outputs", lambda *_: {})
        assert command.run(["outputs"]) == 0

    def test_other_account_raises_before_running(
        self, command: CdkCommand, module_dir: Path, sts: dict
    ):
        sts["sts"] = _Sts(account="999999999999")
        with pytest.raises(CdkError, match="credentials are for account 999999999999"):
            command.run(["deploy"])
        assert self.calls == []

    def test_unreadable_credentials_raise(self, command: CdkCommand, module_dir: Path, sts: dict):
        _error = ClientError(
            {"Error": {"Code": "ExpiredToken", "Message": "x"}}, "GetCallerIdentity"
        )
        sts["sts"] = _Sts(error=_error)
        with pytest.raises(CdkError, match="Cannot tell which account"):
            command.run(["deploy"])
        assert self.calls == []

    def test_unknown_action_raises(self, command: CdkCommand, module_dir: Path, sts: dict):
        with pytest.raises(RunnerError, match="Unknown action"):
            command.run(["up"])


class TestRunOutputs:
    @pytest.fixture(autouse=True)
    def _fetch(self, monkeypatch: pytest.MonkeyPatch):
        self.fetched: list[tuple[str, str]] = []

        def _fetch(stack_name: str, region: str) -> dict[str, str]:
            self.fetched.append((stack_name, region))
            return {"b": "2", "a": "1"}

        monkeypatch.setattr(command_module, "fetch_outputs", _fetch)

    def test_prints_the_outputs_as_json(
        self, command: CdkCommand, sts: dict, capsys: pytest.CaptureFixture[str]
    ):
        assert command.run(["outputs"]) == 0
        assert self.fetched == [("dl-prod-storage-stack", "ap-southeast-2")]
        assert json.loads(capsys.readouterr().out) == {"a": "1", "b": "2"}

    def test_show_secrets_is_accepted(self, command: CdkCommand, sts: dict):
        assert command.run(["outputs", "--show-secrets"]) == 0

    def test_other_options_raise(self, command: CdkCommand, sts: dict):
        with pytest.raises(CdkError, match="outputs does not take --nope"):
            command.run(["outputs", "--nope"])
        assert self.fetched == []

    def test_other_account_raises_before_reading(self, command: CdkCommand, sts: dict):
        sts["sts"] = _Sts(account="999999999999")
        with pytest.raises(CdkError, match="credentials are for account"):
            command.run(["outputs"])
        assert self.fetched == []
