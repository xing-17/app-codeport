import aws_cdk as cdk
from aws_cdk import aws_glue as glue
from aws_cdk import aws_iam as iam
from constructs import Construct

from ...spec import ARTIFACT_PREFIX, GLUE_VERSION


class GlueJobUnit(Construct):
    """
    One Glue Spark job that builds a small pandas DataFrame and prints it. Its role may
    only read the module's files in the bucket and write Glue logs.

    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        number: int,
        prefix: str,
        bucket_name: str,
        script_location: str,
        python_modules: str,
        depends_on: Construct,
    ) -> None:
        super().__init__(scope, construct_id)
        self.job_name: str = f"{prefix}-job-{number}"

        _stack = cdk.Stack.of(self)
        _logs: str = f"arn:aws:logs:{_stack.region}:{_stack.account}:log-group:/aws-glue/*"
        self.role = iam.Role(
            self,
            "Role",
            role_name=f"{self.job_name}-role",
            assumed_by=iam.ServicePrincipal("glue.amazonaws.com"),
            inline_policies={
                "glue": iam.PolicyDocument(
                    statements=[
                        iam.PolicyStatement(
                            actions=["s3:GetObject"],
                            resources=[f"arn:aws:s3:::{bucket_name}/{ARTIFACT_PREFIX}/*"],
                        ),
                        iam.PolicyStatement(
                            actions=[
                                "logs:CreateLogGroup",
                                "logs:CreateLogStream",
                                "logs:PutLogEvents",
                            ],
                            resources=[_logs],
                        ),
                    ]
                )
            },
        )
        self.job = glue.CfnJob(
            self,
            "Job",
            name=self.job_name,
            role=self.role.role_arn,
            glue_version=GLUE_VERSION,
            worker_type="G.1X",
            number_of_workers=2,
            timeout=10,
            max_retries=0,
            command=glue.CfnJob.JobCommandProperty(
                name="glueetl",
                script_location=script_location,
                python_version="3",
            ),
            default_arguments={
                "--additional-python-modules": python_modules,
                "--compute_id": str(number),
            },
        )
        # The script and wheels must be in the bucket before the job can run
        self.job.node.add_dependency(depends_on)
