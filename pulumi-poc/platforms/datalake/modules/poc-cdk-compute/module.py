import aws_cdk as cdk
from constructs import Construct

from engine.cdk.stack import StackFramework
from library.dl_pulumi.dl_aws.dl_lambda.runtime import get_latest_runtime
from workspace import StackContext

from .components.function.infra import LambdaUnit
from .components.job.infra import GlueJobUnit
from .components.package.infra import PackageUnit
from .components.pipeline.infra import PipelineUnit
from .spec import PIPELINES


class Stack(StackFramework):
    def __init__(
        self,
        scope: Construct,
        context: StackContext,
    ) -> None:
        super().__init__(scope, context)

        _prefix: str = f"{context.stackcoord.platform}-poc-cdk-compute"
        _runtime: str = get_latest_runtime()

        # The bucket comes from the upstream stack; no names are copied
        _bucket_name: str = self.upstream("poc-cdk-bucket")["BucketName"]

        self.package_unit = PackageUnit(
            self,
            "Package",
            prefix=_prefix,
            bucket_name=_bucket_name,
            runtime=_runtime,
            build_dir=context.homepath / ".build",
        )

        _states: list[dict[str, str]] = []
        for _n in PIPELINES:
            _function = LambdaUnit(
                self,
                f"Function{_n}",
                number=_n,
                prefix=_prefix,
                layer=self.package_unit.layer,
                runtime=_runtime,
            )
            _job = GlueJobUnit(
                self,
                f"Job{_n}",
                number=_n,
                prefix=_prefix,
                bucket_name=_bucket_name,
                script_location=self.package_unit.glue_script_location,
                python_modules=self.package_unit.glue_modules,
                depends_on=self.package_unit.glue_deployment,
            )
            _pipeline = PipelineUnit(
                self,
                f"States{_n}",
                number=_n,
                prefix=_prefix,
                function=_function.function,
                job_name=_job.job_name,
            )
            _states.append(
                {
                    "key": str(_n),
                    "name": _pipeline.machine_name,
                    "arn": _pipeline.machine.state_machine_arn,
                }
            )

        # What poc-cdk-dashboard reads: a new pipeline in PIPELINES shows up there by itself
        cdk.CfnOutput(self, "StatesList", value=self.to_json_string(_states))
