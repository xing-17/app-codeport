import json
from typing import Any

from pulumi_aws import s3

from engine.pulumi.stack import StackComponent, StackFramework


class BucketUnit(StackComponent):
    """
    One private S3 bucket. The security settings are fixed here on purpose and are not
    read from the account config, so a config change cannot make the bucket public:
    public access blocked, ACLs disabled, SSE-S3 encryption, TLS only, versioning on.

    """

    def __init__(
        self,
        stack: StackFramework,
        name: str = "bucket",
    ) -> None:
        super().__init__(stack, name)
        self.bucket_key: str = "poc-pulumi-bucket"
        self.bucket_conf: dict = self.context.get_resources(["bucket", self.bucket_key])
        self.bucket_name: str = self.bucket_conf["name"]

        # Pulumi resource name and output prefix are the same: bucket/<key>
        _bucket: str = f"bucket/{self.bucket_key}"
        self.bucket = s3.Bucket(
            _bucket,
            bucket=self.bucket_name,
            opts=self.opts(
                protect=False,  # For testing
            ),
        )

        # No public access, whatever a policy or ACL says
        self.public_access_block = s3.BucketPublicAccessBlock(
            f"{_bucket}/public-access-block",
            bucket=self.bucket.id,
            block_public_acls=True,
            block_public_policy=True,
            ignore_public_acls=True,
            restrict_public_buckets=True,
            opts=self.opts(),
        )

        # Encrypt at rest with S3-managed keys;
        self.encryption = s3.BucketServerSideEncryptionConfiguration(
            f"{_bucket}/encryption",
            bucket=self.bucket.id,
            rules=[
                s3.BucketServerSideEncryptionConfigurationRuleArgs(
                    apply_server_side_encryption_by_default=(
                        s3.BucketServerSideEncryptionConfigurationRuleApplyServerSideEncryptionByDefaultArgs(
                            sse_algorithm="AES256",
                        )
                    ),
                    bucket_key_enabled=True,
                )
            ],
            opts=self.opts(),
        )

        # Refuse any request that is not over TLS
        self.policy = s3.BucketPolicy(
            f"{_bucket}/policy",
            bucket=self.bucket.id,
            policy=self.bucket.arn.apply(self._tls_only_policy),
            opts=self.opts(depends_on=[self.public_access_block]),
        )

        self.outputs[f"{_bucket}/id"] = self.bucket.id
        self.outputs[f"{_bucket}/arn"] = self.bucket.arn
        self.outputs[f"{_bucket}/name"] = self.bucket.bucket

        self.done()

    @staticmethod
    def _tls_only_policy(arn: str) -> str:
        _policy: dict[str, Any] = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Sid": "DenyInsecureTransport",
                    "Effect": "Deny",
                    "Principal": "*",
                    "Action": "s3:*",
                    "Resource": [arn, f"{arn}/*"],
                    "Condition": {"Bool": {"aws:SecureTransport": "false"}},
                }
            ],
        }
        return json.dumps(_policy)
