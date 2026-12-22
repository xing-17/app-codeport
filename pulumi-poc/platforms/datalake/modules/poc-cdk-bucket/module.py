import aws_cdk as cdk
from constructs import Construct

from engine.cdk.stack import StackFramework
from workspace import StackContext

from .components.bucket.infra import BucketUnit


class Stack(StackFramework):
    def __init__(
        self,
        scope: Construct,
        context: StackContext,
    ) -> None:
        super().__init__(scope, context)

        self.bucket_unit = BucketUnit(self, "Bucket", context)
        # What poc-cdk-compute reads
        cdk.CfnOutput(
            self,
            "BucketName",
            value=self.bucket_unit.bucket.bucket_name,
        )
