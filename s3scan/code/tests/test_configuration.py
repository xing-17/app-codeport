import json
from unittest.mock import patch

import aws_cdk as cdk
from aws_cdk import aws_kms as kms
from aws_cdk.assertions import Template
import pytest

import app as entrypoint
import constants
from backend.component import Backend
from build_lambda import ASSET, ROOT

KEY = "arn:aws:kms:ap-southeast-2:111122223333:key/example-key-id"


def test_alias_lookup_uses_alias_from_constants(tmp_path):
    app = cdk.App(outdir=str(tmp_path / "alias"))
    stack = cdk.Stack(app, "LookupScope", env=cdk.Environment(
        account="111122223333", region="ap-southeast-2",
    ))
    key = kms.Key.from_key_arn(stack, "ImportedKey", KEY)
    with patch.multiple(constants, SFTP_BUCKET_KMS_ALIAS="alias/example", SFTP_BUCKET_KMS_KEY_ARNS=[]):
        with patch.object(kms.Key, "from_lookup", return_value=key) as lookup:
            Backend(app, "Backend", env=cdk.Environment(
                account="111122223333", region="ap-southeast-2",
            ))
            assert lookup.call_args.kwargs == {"alias_name": "alias/example"}


def test_explicit_key_arns_skip_alias_lookup(tmp_path):
    app = cdk.App(outdir=str(tmp_path / "arns"))
    with patch.multiple(constants, SFTP_BUCKET_KMS_KEY_ARNS=[KEY]):
        with patch.object(kms.Key, "from_lookup") as lookup:
            stack = Backend(app, "Backend", env=cdk.Environment(
                account="111122223333", region="ap-southeast-2",
            ))
            lookup.assert_not_called()
            assert KEY in json.dumps(Template.from_stack(stack).to_json())


def test_placeholder_account_fails_with_clear_message():
    with patch.object(constants, "DEV_ACCOUNT", "xxxxxxx"):
        with pytest.raises(ValueError, match="DEV_ACCOUNT in constants.py"):
            entrypoint.main()


def test_app_uses_constants_from_another_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # Even conflicting CDK context must not override constants.py.
    app = cdk.App(outdir=str(tmp_path / "assembly"), context={"bucket_name": "wrong-context-bucket"})
    with patch.multiple(constants, DEV_ACCOUNT="111122223333", DEV_REGION="ap-southeast-2",
                        STACK_NAME="PortableTest", SFTP_BUCKET_NAME="configured-bucket",
                        SFTP_BUCKET_KMS_KEY_ARNS=[KEY], ENABLE_AUTO_DELETE=False):
        with patch.object(entrypoint.cdk, "App", return_value=app):
            entrypoint.main()
    template = json.loads((tmp_path / "assembly" / "PortableTest.template.json").read_text())
    plan = next(r for r in template["Resources"].values()
                if r["Type"] == "AWS::GuardDuty::MalwareProtectionPlan")
    assert plan["Properties"]["ProtectedResource"]["S3Bucket"]["BucketName"] == "configured-bucket"


def test_asset_contains_pinned_sdk_and_handler():
    for path in ["boto3/__init__.py", "botocore/__init__.py", "delete_infected.py"]:
        assert (ASSET / path).is_file()
    assert (ASSET / "delete_infected.py").read_bytes() == (
        ROOT / "backend/malware_protection/handlers/delete_infected.py"
    ).read_bytes()
