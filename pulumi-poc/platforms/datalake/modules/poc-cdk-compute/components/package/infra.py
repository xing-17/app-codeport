from pathlib import Path

from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from constructs import Construct

from ...spec import (
    ARTIFACT_PREFIX,
    GLUE_PLATFORM,
    GLUE_PY_VERSION,
    LAMBDA_PLATFORM,
)
from .wheels import build_glue_bundle, build_layer_zip, fetch_wheels

_JOBS_DIR: Path = Path(__file__).resolve().parents[2] / "jobs"


class PackageUnit(Construct):
    """
    What the functions and jobs need besides their own code: a Lambda layer (arm64) from
    PackageStore, an asset of the stack, and the Glue script and wheels (x86_64), copied
    into the poc-cdk-bucket bucket by a BucketDeployment. Wheels of the same version are
    fetched once and reused from `.store/`.

    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        prefix: str,
        bucket_name: str,
        runtime: str,
        build_dir: Path,
    ) -> None:
        super().__init__(scope, construct_id)

        # Lambda layer: wheels unpacked into one zip
        _lambda_wheels = fetch_wheels(runtime.removeprefix("python"), LAMBDA_PLATFORM, "arm64")
        _layer_zip: Path = build_layer_zip(_lambda_wheels, build_dir)
        self.layer = lambda_.LayerVersion(
            self,
            "Layer",
            layer_version_name=f"{prefix}-pandas",
            code=lambda_.Code.from_asset(str(_layer_zip)),
            compatible_runtimes=[lambda_.Runtime(runtime, lambda_.RuntimeFamily.PYTHON)],
            compatible_architectures=[lambda_.Architecture.ARM_64],
        )

        # Glue: pip installs these from S3 through `--additional-python-modules`
        _glue_wheels = fetch_wheels(GLUE_PY_VERSION, GLUE_PLATFORM, "x86")
        _bundle: Path = build_glue_bundle(_glue_wheels, _JOBS_DIR / "dataframe_job.py", build_dir)
        _prefix: str = f"{ARTIFACT_PREFIX}/glue"
        self.glue_deployment = s3deploy.BucketDeployment(
            self,
            "GlueFiles",
            sources=[s3deploy.Source.asset(str(_bundle))],
            destination_bucket=s3.Bucket.from_bucket_name(self, "Bucket", bucket_name),
            destination_key_prefix=_prefix,
        )
        self.glue_script_location: str = f"s3://{bucket_name}/{_prefix}/dataframe_job.py"
        self.glue_modules: str = ",".join(
            f"s3://{bucket_name}/{_prefix}/wheels/{_w.name}"
            for _w in sorted(_glue_wheels, key=lambda _w: _w.name)
        )
