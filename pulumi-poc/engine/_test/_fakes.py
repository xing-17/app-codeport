from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from workspace import ModulesGraph, NotFoundError
from workspace.profile import AccountProfile

# network <- storage <- app
_UPSTREAMS: dict[str, list[str]] = {"network": [], "storage": ["network"], "app": ["storage"]}


class FakePlatform:
    code = "dl"

    def __init__(
        self,
        engines: dict[str, str] | None = None,
        stack_names: dict[str, str] | None = None,
    ) -> None:
        _engines: dict[str, str] = engines or {}
        _names: dict[str, str] = stack_names or {}
        self._modules: dict[str, Any] = {
            _code: SimpleNamespace(
                code=_code,
                homepath=Path(f"/app/modules/{_code}"),
                profile=SimpleNamespace(
                    upstream_modules=_ups,
                    engine=_engines.get(_code, "pulumi"),
                    cdk=SimpleNamespace(stack_name=_names[_code]) if _code in _names else None,
                ),
            )
            for _code, _ups in _UPSTREAMS.items()
        }
        self.modules_graph = ModulesGraph(self._modules.values())

    def get_account(self, code: str) -> Any:
        if code != "prod":
            raise NotFoundError(f"Account with code '{code}' not found")
        _profile = AccountProfile(
            code="prod",
            account="123456789012",
            region="ap-southeast-2",
            bootstrap={"state_bucket": "datalake-prod-pulumi-states"},  # type: ignore[arg-type]
        )
        return SimpleNamespace(code="prod", profile=_profile)

    def get_module(self, code: str) -> Any:
        if code not in self._modules:
            raise NotFoundError(f"Module with code '{code}' not found")
        return self._modules[code]


class FakeWorkspace:
    def __init__(
        self,
        engines: dict[str, str] | None = None,
        stack_names: dict[str, str] | None = None,
    ) -> None:
        self.engines = engines
        self.stack_names = stack_names

    def get_platform(self, code: str) -> Any:
        if code != "dl":
            raise NotFoundError(f"Platform with code '{code}' not found")
        return FakePlatform(self.engines, self.stack_names)
