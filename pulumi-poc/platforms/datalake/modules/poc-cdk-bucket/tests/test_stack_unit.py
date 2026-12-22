import importlib

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from workspace import StackContext

# The module directory name has a hyphen, so it can only be imported by string, as the program does
Stack = importlib.import_module("poc-cdk-bucket.module").Stack


@pytest.fixture(scope="module")
def stack() -> cdk.Stack:
    _context = StackContext.from_workspace("dl", "dev", "poc-cdk-bucket")
    return Stack(cdk.App(), _context)


@pytest.fixture(scope="module")
def template(stack: cdk.Stack) -> Template:
    return Template.from_stack(stack)


class TestPocCdkStack:
    def test_stack_name_is_the_stackname(self, stack: cdk.Stack):
        assert stack.stack_name == "dl-dev-poc-cdk-bucket-stack"

    def test_stack_is_in_the_account_of_the_context(self, stack: cdk.Stack):
        assert stack.region == "ap-southeast-2"

    def test_creates_one_bucket(self, template: Template):
        template.resource_count_is("AWS::S3::Bucket", 1)

    def test_bucket_has_the_configured_name(self, template: Template):
        template.has_resource_properties(
            "AWS::S3::Bucket", {"BucketName": "s3-stockland-sy-dl-d-poc-cdk"}
        )

    def test_blocks_all_public_access(self, template: Template):
        template.has_resource_properties(
            "AWS::S3::Bucket",
            {
                "PublicAccessBlockConfiguration": {
                    "BlockPublicAcls": True,
                    "BlockPublicPolicy": True,
                    "IgnorePublicAcls": True,
                    "RestrictPublicBuckets": True,
                }
            },
        )

    def test_encrypts_at_rest(self, template: Template):
        template.has_resource_properties(
            "AWS::S3::Bucket",
            {
                "BucketEncryption": {
                    "ServerSideEncryptionConfiguration": [
                        {"ServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}
                    ]
                }
            },
        )

    def test_versioning_is_on(self, template: Template):
        template.has_resource_properties(
            "AWS::S3::Bucket", {"VersioningConfiguration": {"Status": "Enabled"}}
        )

    def test_allows_only_tls(self, template: Template):
        template.has_resource_properties(
            "AWS::S3::BucketPolicy",
            {
                "PolicyDocument": {
                    "Statement": Match.array_with(
                        [
                            Match.object_like(
                                {
                                    "Effect": "Deny",
                                    "Condition": {"Bool": {"aws:SecureTransport": "false"}},
                                }
                            )
                        ]
                    )
                }
            },
        )

    def test_tags_come_from_the_layers(self, template: Template):
        template.has_resource_properties(
            "AWS::S3::Bucket",
            {
                "Tags": Match.array_with(
                    [
                        {"Key": "module_code", "Value": "poc-cdk-bucket"},
                        {"Key": "platform_name", "Value": "datalake"},
                    ]
                )
            },
        )

    def test_exports_the_bucket_name(self, template: Template):
        template.has_output("BucketName", {})
