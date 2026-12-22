from aws_cdk import RemovalPolicy
from aws_cdk import aws_s3 as s3
from constructs import Construct

from workspace import StackContext


class BucketUnit(Construct):
    """
    One private S3 bucket. The security settings are fixed here on purpose and are not
    read from the account config, so a config change cannot make the bucket public:
    public access blocked, ACLs disabled, SSE-S3 encryption, TLS only, versioning on.

    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        context: StackContext,
    ) -> None:
        super().__init__(scope, construct_id)
        self.bucket_key: str = "poc-cdk-bucket"
        self.bucket_conf: dict = context.get_resources(["bucket", self.bucket_key])
        self.bucket_name: str = self.bucket_conf["name"]

        self.bucket = s3.Bucket(
            self,
            "Bucket",
            bucket_name=self.bucket_name,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            enforce_ssl=True,
            object_ownership=s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
            versioned=True,
            # For testing: destroy removes the bucket, as the Pulumi bucket does
            removal_policy=RemovalPolicy.DESTROY,
        )
