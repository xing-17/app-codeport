from aws_cdk import aws_s3 as s3
from constructs import Construct


class BucketUnit(Construct):
    """
    One private S3 bucket. The security settings are fixed here on purpose:
    public access blocked, ACLs disabled, SSE-S3 encryption, TLS only, versioning on.

    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
    ) -> None:
        super().__init__(scope, construct_id)

        self.bucket = s3.Bucket(
            self,
            "Bucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            versioned=True,
        )
