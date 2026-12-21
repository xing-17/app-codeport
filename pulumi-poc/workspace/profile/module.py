from __future__ import annotations

from typing import (
    ClassVar,
    Literal,
    Self,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from ._base import BaseProfile


class ModuleCdk(BaseModel):
    """
    The `cdk` settings of a module whose engine is `cdk`.

    Args:
    ----------
    stack_name (str | None):
        CloudFormation stack name template, default is the stack name of the
        module, `<platform>-<account>-<module>-stack`. Set it to adopt a stack
        that already exists under another name. May use `{platform}`,
        `{account}`, `{module}`, `{account_id}` and `{region}`; whether the
        result is a valid name is checked where it is filled in.

    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
    )

    stack_name: str | None = Field(
        default=None,
        description="CloudFormation stack name template, default is derived from the codes",
        min_length=1,
    )


class ModuleProfile(BaseProfile):
    """
    Settings of one module, a deployable part of a platform.

    Files:
    ----------
    ```
    <home>/platforms/<platform name>/modules/<module name>/module.yml
    <home>/platforms/<platform name>/modules/<module name>/module.env
    <home>/platforms/<platform name>/modules/<module name>/module.py
    ```

    Args:
    ----------
    engine (str):
        The IaC engine of the module, `pulumi` or `cdk`, default is `pulumi`
    upstream_modules (list[str]):
        Codes of the modules that must come before this one, default is empty.
        No duplicates, and not the module's own code. Whether they exist and
        whether they form a cycle is checked at platform level, not here.
    cdk (ModuleCdk | None):
        Settings of the `cdk` engine, default is None; only allowed when
        `engine` is `cdk`

    """

    kind: ClassVar[str] = "module"

    # [parent]: code(str)
    # [parent]: name(str | None) = None
    # [parent]: alias(str | None) = None
    # [parent]: description(str | None) = None
    # [parent]: resources(Mapping[str, Any]) = {}
    # [parent]: tags(Mapping[str, str]) = {}

    engine: Literal["pulumi", "cdk"] = Field(
        default="pulumi",
        description="IaC engine of the module, `pulumi` or `cdk`",
    )
    upstream_modules: tuple[str, ...] = Field(
        default=(),
        description="Codes of upstream modules, default is empty",
    )
    cdk: ModuleCdk | None = Field(
        default=None,
        description="Settings of the `cdk` engine, only for `engine: cdk`",
    )

    @field_validator("upstream_modules")
    @classmethod
    def _check_unique(
        cls,
        v: tuple[str, ...],
    ) -> tuple[str, ...]:
        _dups: list[str] = sorted({c for c in v if v.count(c) > 1})
        if _dups:
            _expr: str = ", ".join(_dups)
            _msg: str = f"upstream_modules has duplicates: {_expr}"
            raise ValueError(_msg)
        return v

    @model_validator(mode="after")
    def _check_not_self(self) -> Self:
        if self.code in self.upstream_modules:
            _msg: str = f"module '{self.code}' cannot depend on itself"
            raise ValueError(_msg)
        return self

    @model_validator(mode="after")
    def _check_cdk_engine(self) -> Self:
        if self.cdk is not None and self.engine != "cdk":
            _msg: str = f"module '{self.code}' has cdk settings but its engine is '{self.engine}'"
            raise ValueError(_msg)
        return self
