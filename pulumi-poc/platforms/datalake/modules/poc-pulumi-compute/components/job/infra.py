import pulumi
from pulumi_aws import glue, iam, s3

from engine.pulumi.stack import StackComponent, StackFramework

from ...spec import ARTIFACT_PREFIX, GLUE_VERSION
from ..iam import policy, trust_policy


class GlueJobUnit(StackComponent):
    """
    One Glue Spark job that builds a small pandas DataFrame and prints it. Its role may only
    read the module's files in the bucket and write Glue logs.

    """

    def __init__(
        self,
        stack: StackFramework,
        number: int,
        prefix: str,
        bucket_arn: pulumi.Input[str],
        script_location: pulumi.Input[str],
        python_modules: pulumi.Input[str],
        depends_on: list[s3.BucketObject],
    ) -> None:
        super().__init__(stack, f"job-{number}")
        self.job_name: str = f"{prefix}-job-{number}"
        _key: str = f"job-{number}"

        _logs: str = (
            f"arn:aws:logs:{self.context.region}:{self.context.account_id}:log-group:/aws-glue/*"
        )
        self.role = iam.Role(
            f"role/{_key}",
            name=f"{self.job_name}-role",
            assume_role_policy=trust_policy("glue.amazonaws.com"),
            opts=self.opts(),
        )
        self.role_policy = iam.RolePolicy(
            f"role-policy/{_key}",
            role=self.role.id,
            policy=pulumi.Output.from_input(bucket_arn).apply(
                lambda _arn: policy(
                    [
                        {
                            "Effect": "Allow",
                            "Action": "s3:GetObject",
                            "Resource": f"{_arn}/{ARTIFACT_PREFIX}/*",
                        },
                        {
                            "Effect": "Allow",
                            "Action": [
                                "logs:CreateLogGroup",
                                "logs:CreateLogStream",
                                "logs:PutLogEvents",
                            ],
                            "Resource": _logs,
                        },
                    ]
                )
            ),
            opts=self.opts(),
        )
        self.job = glue.Job(
            f"glue-job/{_key}",
            name=self.job_name,
            role_arn=self.role.arn,
            glue_version=GLUE_VERSION,
            worker_type="G.1X",
            number_of_workers=2,
            timeout=10,
            max_retries=0,
            command=glue.JobCommandArgs(
                name="glueetl",
                script_location=script_location,
                python_version="3",
            ),
            default_arguments={
                "--additional-python-modules": python_modules,
                "--compute_id": str(number),
            },
            opts=self.opts(depends_on=[self.role_policy, *depends_on]),
        )

        self.outputs[f"glue-job/{_key}/name"] = self.job.name
        self.outputs[f"glue-job/{_key}/arn"] = self.job.arn
        self.done()
