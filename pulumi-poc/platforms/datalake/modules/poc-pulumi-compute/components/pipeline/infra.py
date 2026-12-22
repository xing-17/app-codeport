import json

import pulumi
from pulumi_aws import iam, sfn

from engine.pulumi.stack import StackComponent, StackFramework

from ..iam import policy, trust_policy


class PipelineUnit(StackComponent):
    """
    One state machine: the Lambda function, then the Glue job with the function's row count.
    Its role may only call that one function and that one job, built from the resources it
    is given.

    """

    def __init__(
        self,
        stack: StackFramework,
        number: int,
        prefix: str,
        function_arn: pulumi.Input[str],
        job_name: str,
        job_arn: pulumi.Input[str],
    ) -> None:
        super().__init__(stack, f"states-{number}")
        self.machine_name: str = f"{prefix}-states-{number}"
        _key: str = f"states-{number}"

        self.role = iam.Role(
            f"role/{_key}",
            name=f"{self.machine_name}-role",
            assume_role_policy=trust_policy("states.amazonaws.com"),
            opts=self.opts(),
        )
        self.role_policy = iam.RolePolicy(
            f"role-policy/{_key}",
            role=self.role.id,
            policy=pulumi.Output.all(function_arn, job_arn).apply(
                lambda _a: policy(
                    [
                        {
                            "Effect": "Allow",
                            "Action": "lambda:InvokeFunction",
                            "Resource": _a[0],
                        },
                        {
                            "Effect": "Allow",
                            "Action": [
                                "glue:StartJobRun",
                                "glue:GetJobRun",
                                "glue:GetJobRuns",
                                "glue:BatchStopJobRun",
                            ],
                            "Resource": _a[1],
                        },
                    ]
                )
            ),
            opts=self.opts(),
        )
        self.machine = sfn.StateMachine(
            f"sfn/{_key}",
            name=self.machine_name,
            role_arn=self.role.arn,
            definition=pulumi.Output.from_input(function_arn).apply(
                lambda _arn: self._definition(_arn, job_name)
            ),
            opts=self.opts(depends_on=[self.role_policy]),
        )

        self.outputs[f"sfn/{_key}/name"] = self.machine.name
        self.outputs[f"sfn/{_key}/arn"] = self.machine.arn
        self.done()

    @staticmethod
    def _definition(function_arn: str, job_name: str) -> str:
        return json.dumps(
            {
                "Comment": "lambda -> glue job",
                "StartAt": "Compute",
                "States": {
                    "Compute": {
                        "Type": "Task",
                        "Resource": "arn:aws:states:::lambda:invoke",
                        "Parameters": {"FunctionName": function_arn, "Payload.$": "$"},
                        "OutputPath": "$.Payload",
                        "Next": "Job",
                    },
                    "Job": {
                        "Type": "Task",
                        "Resource": "arn:aws:states:::glue:startJobRun.sync",
                        "Parameters": {
                            "JobName": job_name,
                            "Arguments": {"--rows.$": "States.Format('{}', $.rows)"},
                        },
                        "End": True,
                    },
                },
            }
        )
