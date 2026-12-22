from pathlib import Path

from aws_cdk import Duration, RemovalPolicy
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from constructs import Construct

from ...spec import LAMBDA_ARCH

_HANDLERS: Path = Path(__file__).resolve().parents[2] / "handlers"


class LambdaUnit(Construct):
    """
    One function that builds a small pandas DataFrame and prints it. Its role may only
    write to its own log group.

    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        number: int,
        prefix: str,
        layer: lambda_.ILayerVersion,
        runtime: str,
    ) -> None:
        super().__init__(scope, construct_id)
        self.fn_name: str = f"{prefix}-{number}"

        self.log_group = logs.LogGroup(
            self,
            "LogGroup",
            log_group_name=f"/aws/lambda/{self.fn_name}",
            retention=logs.RetentionDays.TWO_WEEKS,
            removal_policy=RemovalPolicy.DESTROY,
        )
        self.role = iam.Role(
            self,
            "Role",
            role_name=f"{self.fn_name}-role",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
        )
        self.log_group.grant_write(self.role)
        self.function = lambda_.Function(
            self,
            "Function",
            function_name=self.fn_name,
            role=self.role,
            runtime=lambda_.Runtime(runtime, lambda_.RuntimeFamily.PYTHON),
            handler="dataframe.handler",
            architecture=lambda_.Architecture.ARM_64
            if LAMBDA_ARCH == "arm64"
            else lambda_.Architecture.X86_64,
            layers=[layer],
            memory_size=256,
            timeout=Duration.seconds(30),
            code=lambda_.Code.from_asset(str(_HANDLERS), exclude=["__pycache__", "*.pyc"]),
            environment={"COMPUTE_ID": str(number)},
            log_group=self.log_group,
        )
