import pulumi

from engine.pulumi.stack import StackContext, StackFramework
from library.dl_pulumi.dl_aws.dl_lambda.runtime import get_latest_runtime

from .components.function.infra import LambdaUnit
from .components.job.infra import GlueJobUnit
from .components.package.infra import PackageUnit
from .components.pipeline.infra import PipelineUnit
from .spec import PIPELINES


class Stack(StackFramework):
    def __init__(
        self,
        context: StackContext,
    ) -> None:
        super().__init__(context)

        _prefix: str = f"{context.stackcoord.platform}-poc-pulumi-compute"
        _runtime: str = get_latest_runtime()

        # The bucket comes from the upstream stack; no names or ARNs are copied
        _bucket = self.upstream("poc-pulumi-bucket")
        _bucket_name = _bucket.require("bucket/poc-pulumi-bucket/name")
        _bucket_arn = _bucket.require("bucket/poc-pulumi-bucket/arn")

        self.package_unit = PackageUnit(self, _prefix, _bucket_name, _runtime)

        _states: list[dict[str, pulumi.Output[str] | str]] = []
        for _n in PIPELINES:
            _function = LambdaUnit(self, _n, _prefix, self.package_unit.layer.arn, _runtime)
            _job = GlueJobUnit(
                self,
                _n,
                _prefix,
                _bucket_arn,
                self.package_unit.glue_script_location,
                self.package_unit.glue_modules,
                self.package_unit.glue_objects,
            )
            _pipeline = PipelineUnit(
                self,
                _n,
                _prefix,
                _function.function.arn,
                _job.job_name,
                _job.job.arn,
            )
            _states.append(
                {"key": str(_n), "name": _pipeline.machine.name, "arn": _pipeline.machine.arn}
            )

        # What poc-pulumi-dashboard reads: a new pipeline in PIPELINES shows up there by itself
        self.outputs["states/list"] = _states
