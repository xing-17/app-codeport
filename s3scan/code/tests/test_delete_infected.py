import copy

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.stub import Stubber

from backend.malware_protection.handlers import delete_infected as runtime


@pytest.fixture
def setup(monkeypatch):
    settings = {
        "ENABLE_AUTO_DELETE": "true",
        "ALLOWED_BUCKET": "example-existing-upload-bucket",
        "EXPECTED_ACCOUNT": "111122223333",
        "EXPECTED_REGION": "ap-southeast-2",
        "PROTECTION_PLAN_ARN": "arn:aws:guardduty:ap-southeast-2:111122223333:malware-protection-plan/test",
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    client = boto3.client(
        "s3", region_name="ap-southeast-2", aws_access_key_id="test", aws_secret_access_key="test"
    )
    monkeypatch.setattr(runtime, "_s3", client)
    event = {
        "id": "test-event",
        "source": "aws.guardduty",
        "detail-type": "GuardDuty Malware Protection Object Scan Result",
        "account": settings["EXPECTED_ACCOUNT"],
        "region": settings["EXPECTED_REGION"],
        "resources": [settings["PROTECTION_PLAN_ARN"]],
        "detail": {
            "scanStatus": "COMPLETED",
            "scanResultDetails": {"scanResultStatus": "THREATS_FOUND"},
            "s3ObjectDetails": {
                "bucketName": settings["ALLOWED_BUCKET"],
                "objectKey": "uploads/a+b%20file.txt",
                "versionId": "version-1",
            },
        },
    }
    return event, client


def params(event):
    obj = event["detail"]["s3ObjectDetails"]
    return {
        "Bucket": obj["bucketName"],
        "Key": obj["objectKey"],
        "ExpectedBucketOwner": event["account"],
    }


def test_deletion_disabled_by_default(setup, monkeypatch):
    event, client = setup
    monkeypatch.delenv("ENABLE_AUTO_DELETE")
    with Stubber(client):
        assert runtime.handler(event, None)["status"] == "disabled"


def test_exact_version_and_repeated_events(setup):
    event, client = setup
    expected = {**params(event), "VersionId": "version-1"}
    with Stubber(client) as stub:
        stub.add_response("delete_object", {}, expected)
        stub.add_response("delete_object", {}, expected)
        for _ in range(2):
            assert runtime.handler(event, None)["status"] == "delete_request_succeeded"
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("version", [None, "null"])
def test_unversioned_or_null_version_requires_conditional_delete(setup, version):
    event, client = setup
    obj = event["detail"]["s3ObjectDetails"]
    obj["versionId"] = version
    obj["eTag"] = "abc123"
    expected = {**params(event), "IfMatch": "abc123"}
    if version == "null":
        expected["VersionId"] = "null"
    with Stubber(client) as stub:
        stub.add_response("delete_object", {}, expected)
        runtime.handler(event, None)
        stub.assert_no_pending_responses()


@pytest.mark.parametrize(
    "change", ["bucket", "plan", "account", "region", "source", "clean", "failed"]
)
def test_rejects_wrong_or_non_threat_events(setup, change):
    original, client = setup
    event = copy.deepcopy(original)
    if change == "bucket":
        event["detail"]["s3ObjectDetails"]["bucketName"] = "other-bucket"
    if change == "plan":
        event["resources"] = ["other-plan"]
    if change in ("account", "region", "source"):
        event[change] = "wrong"
    if change == "clean":
        event["detail"]["scanResultDetails"]["scanResultStatus"] = "NO_THREATS_FOUND"
    if change == "failed":
        event["detail"]["scanStatus"] = "FAILED"
    with Stubber(client), pytest.raises(ValueError):
        runtime.handler(event, None)


@pytest.mark.parametrize("etag", [None, "", "*", '"*"'])
def test_refuses_unconditional_delete(setup, etag):
    event, client = setup
    obj = event["detail"]["s3ObjectDetails"]
    obj.pop("versionId")
    obj["eTag"] = etag
    with Stubber(client), pytest.raises(ValueError):
        runtime.handler(event, None)


@pytest.mark.parametrize("code,status", [("PreconditionFailed", 412), ("AccessDenied", 403)])
def test_overwrite_and_access_errors_surface_for_failure_handling(setup, code, status):
    event, client = setup
    obj = event["detail"]["s3ObjectDetails"]
    obj.pop("versionId")
    obj["eTag"] = "old-etag"
    with Stubber(client) as stub:
        stub.add_client_error(
            "delete_object",
            code,
            http_status_code=status,
            expected_params={**params(event), "IfMatch": "old-etag"},
        )
        with pytest.raises(ClientError):
            runtime.handler(event, None)
        stub.assert_no_pending_responses()
