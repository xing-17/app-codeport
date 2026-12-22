from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_stepfunctions as sfn
from aws_cdk import aws_stepfunctions_tasks as tasks
from constructs import Construct


class PipelineUnit(Construct):
    """
    One state machine: the Lambda function, then the Glue job with the function's row
    count. Its role may only call that one function and that one job, which the task
    constructs grant by themselves.

    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        number: int,
        prefix: str,
        function: lambda_.IFunction,
        job_name: str,
    ) -> None:
        super().__init__(scope, construct_id)
        self.machine_name: str = f"{prefix}-states-{number}"

        _compute = tasks.LambdaInvoke(
            self,
            "Compute",
            lambda_function=function,
            payload_response_only=True,
        )
        _job = tasks.GlueStartJobRun(
            self,
            "Job",
            glue_job_name=job_name,
            integration_pattern=sfn.IntegrationPattern.RUN_JOB,
            arguments=sfn.TaskInput.from_object(
                {"--rows": sfn.JsonPath.format("{}", sfn.JsonPath.string_at("$.rows"))}
            ),
        )
        self.role = iam.Role(
            self,
            "Role",
            role_name=f"{self.machine_name}-role",
            assumed_by=iam.ServicePrincipal("states.amazonaws.com"),
        )
        self.machine = sfn.StateMachine(
            self,
            "Machine",
            state_machine_name=self.machine_name,
            role=self.role,
            definition_body=sfn.DefinitionBody.from_chainable(_compute.next(_job)),
            comment="lambda -> glue job",
        )
