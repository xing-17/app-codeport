from __future__ import annotations

import pytest

from engine.cdk import CdkError, resolve_stack_name
from workspace import StackCoord

COORD = StackCoord(platform="dl", account="prod", module="storage")


def _resolve(template: str | None) -> str:
    return resolve_stack_name(
        COORD, account_id="123456789012", region="ap-southeast-2", template=template
    )


class TestResolveStackName:
    def test_default_is_the_stackname(self):
        assert _resolve(None) == "dl-prod-storage-stack"

    def test_template_without_placeholders(self):
        assert _resolve("appflows-app-stack") == "appflows-app-stack"

    def test_placeholders(self):
        _name = _resolve("{platform}-{account}-{module}-{account_id}-{region}")
        assert _name == "dl-prod-storage-123456789012-ap-southeast-2"

    @pytest.mark.parametrize("template", ["{branch}-stack", "{0}-stack", "{module", "a}"])
    def test_bad_template_raises(self, template: str):
        with pytest.raises(CdkError, match="Invalid stack_name"):
            _resolve(template)

    @pytest.mark.parametrize("template", ["1-stack", "-stack", "a_b", "a b", "a" * 129])
    def test_invalid_name_raises(self, template: str):
        with pytest.raises(CdkError, match="not valid"):
            _resolve(template)

    def test_longest_valid_name(self):
        assert len(_resolve("a" * 128)) == 128
