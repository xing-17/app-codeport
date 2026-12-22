from pathlib import Path

import pulumi
from pulumi_aws import cloudwatch, iam, lambda_

from engine.pulumi.stack import StackComponent, StackFramework

from ...spec import LAMBDA_ARCH
from ..iam import policy, trust_policy

_HANDLER: Path = Path(__file__).resolve().parents[2] / "handlers" / "dataframe.py"


class LambdaUnit(StackComponent):
    """
    One function that builds a small pandas DataFrame and prints it. Its role may only
    write to its own log group.

    """

    def __init__(
        self,
        stack: StackFramework,
        number: int,
        prefix: str,
        layer_arn: pulumi.Input[str],
        runtime: str,
    ) -> None:
        super().__init__(stack, f"function-{number}")
        self.fn_name: str = f"{prefix}-{number}"
        _key: str = f"compute-{number}"

        self.log_group = cloudwatch.LogGroup(
            f"log-group/{_key}",
            name=f"/aws/lambda/{self.fn_name}",
            retention_in_days=14,
            opts=self.opts(),
        )
        self.role = iam.Role(
            f"role/{_key}",
            name=f"{self.fn_name}-role",
            assume_role_policy=trust_policy("lambda.amazonaws.com"),
            opts=self.opts(),
        )
        self.role_policy = iam.RolePolicy(
            f"role-policy/{_key}",
            role=self.role.id,
            policy=self.log_group.arn.apply(
                lambda _arn: policy(
                    [
                        {
                            "Effect": "Allow",
                            "Action": ["logs:CreateLogStream", "logs:PutLogEvents"],
                            "Resource": f"{_arn}:*",
                        }
                    ]
                )
            ),
            opts=self.opts(),
        )
        self.function = lambda_.Function(
            f"lambda/{_key}",
            name=self.fn_name,
            role=self.role.arn,
            runtime=runtime,
            handler="app.handler",
            architectures=[LAMBDA_ARCH],
            layers=[layer_arn],
            memory_size=256,
            timeout=30,
            code=pulumi.AssetArchive({"app.py": pulumi.FileAsset(str(_HANDLER))}),
            environment=lambda_.FunctionEnvironmentArgs(variables={"COMPUTE_ID": str(number)}),
            opts=self.opts(depends_on=[self.log_group, self.role_policy]),
        )

        self.outputs[f"lambda/{_key}/name"] = self.function.name
        self.outputs[f"lambda/{_key}/arn"] = self.function.arn
        self.done()
