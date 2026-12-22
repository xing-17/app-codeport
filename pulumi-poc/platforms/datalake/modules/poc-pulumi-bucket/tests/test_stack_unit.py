import importlib
import json

from engine.pulumi.stack.testing import StackTestCase

# The module directory name has a hyphen, so it can only be imported by string, as the program does
Stack = importlib.import_module("poc-pulumi-bucket.module").Stack

_BUCKET = "bucket/poc-pulumi-bucket"


class TestPocBucketStack(StackTestCase):
    module = "poc-pulumi-bucket"
    resources = {"bucket": {"poc-pulumi-bucket": {"name": "test-poc-pulumi-bucket"}}}

    def test_creates_bucket_with_configured_name(self):
        self.build(Stack)
        _bucket = self.resource(_BUCKET, "aws:s3/bucket:Bucket")
        assert _bucket.inputs["bucket"] == "test-poc-pulumi-bucket"

    def test_blocks_all_public_access(self):
        self.build(Stack)
        _block = self.resource(
            f"{_BUCKET}/public-access-block",
            "aws:s3/bucketPublicAccessBlock:BucketPublicAccessBlock",
        )
        for _key in (
            "blockPublicAcls",
            "blockPublicPolicy",
            "ignorePublicAcls",
            "restrictPublicBuckets",
        ):
            assert _block.inputs[_key] is True, _key

    def test_encrypts_at_rest(self):
        self.build(Stack)
        _enc = self.resource(f"{_BUCKET}/encryption")
        _rule = _enc.inputs["rules"][0]
        assert _rule["applyServerSideEncryptionByDefault"]["sseAlgorithm"] == "AES256"

    def test_denies_insecure_transport(self):
        _stack = self.build(Stack)
        _policy = self.resource(f"{_BUCKET}/policy", "aws:s3/bucketPolicy:BucketPolicy")
        _doc = json.loads(_policy.inputs["policy"])
        _statement = _doc["Statement"][0]
        assert _statement["Effect"] == "Deny"
        assert _statement["Condition"] == {"Bool": {"aws:SecureTransport": "false"}}
        assert _statement["Resource"] == [
            "arn:aws:s3:::test-poc-pulumi-bucket",
            "arn:aws:s3:::test-poc-pulumi-bucket/*",
        ]
        assert self.resolve(_stack.outputs[f"{_BUCKET}/name"]) == "test-poc-pulumi-bucket"
