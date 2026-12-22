from pathlib import Path

import pulumi
from pulumi_aws import lambda_, s3

from engine.pulumi.stack import StackComponent, StackFramework

from ...spec import (
    ARTIFACT_PREFIX,
    GLUE_PLATFORM,
    GLUE_PY_VERSION,
    LAMBDA_ARCH,
    LAMBDA_PLATFORM,
)
from .wheels import build_layer_zip, fetch_wheels

_JOBS_DIR: Path = Path(__file__).resolve().parents[2] / "jobs"


class PackageUnit(StackComponent):
    """
    What the functions and jobs need besides their own code, all kept in the poc-pulumi-bucket bucket:
    a Lambda layer (arm64) and the wheels for Glue (x86_64), both from PackageStore, and the
    Glue script. Wheels of the same version are fetched once and reused from `.store/`.

    """

    def __init__(
        self,
        stack: StackFramework,
        prefix: str,
        bucket_name: pulumi.Input[str],
        runtime: str,
        name: str = "package",
    ) -> None:
        super().__init__(stack, name)
        _bucket = pulumi.Output.from_input(bucket_name)

        # Lambda layer: wheels unpacked into one zip
        _lambda_wheels = fetch_wheels(runtime.removeprefix("python"), LAMBDA_PLATFORM, "arm64")
        _layer_zip: Path = build_layer_zip(_lambda_wheels, self.context.homepath / ".build")
        self.layer_object = s3.BucketObject(
            "object/layer",
            bucket=bucket_name,
            key=f"{ARTIFACT_PREFIX}/lambda/{_layer_zip.name}",
            source=pulumi.FileAsset(str(_layer_zip)),
            opts=self.opts(),
        )
        self.layer = lambda_.LayerVersion(
            "layer/pandas",
            layer_name=f"{prefix}-pandas",
            s3_bucket=bucket_name,
            s3_key=self.layer_object.key,
            compatible_runtimes=[runtime],
            compatible_architectures=[LAMBDA_ARCH],
            opts=self.opts(),
        )

        # Glue: pip installs these from S3 through `--additional-python-modules`
        _glue_wheels = fetch_wheels(GLUE_PY_VERSION, GLUE_PLATFORM, "x86")
        self.glue_objects: list[s3.BucketObject] = []
        _wheel_keys: list[str] = []
        for _wheel in _glue_wheels:
            _key: str = f"{ARTIFACT_PREFIX}/glue/wheels/{_wheel.name}"
            _wheel_keys.append(_key)
            self.glue_objects.append(
                s3.BucketObject(
                    f"object/wheel/{_wheel.name.split('-')[0]}",
                    bucket=bucket_name,
                    key=_key,
                    source=pulumi.FileAsset(str(_wheel)),
                    opts=self.opts(),
                )
            )
        self.glue_modules: pulumi.Output[str] = _bucket.apply(
            lambda _b: ",".join(f"s3://{_b}/{_k}" for _k in _wheel_keys)
        )

        _script_key: str = f"{ARTIFACT_PREFIX}/glue/dataframe_job.py"
        self.glue_objects.append(
            s3.BucketObject(
                "object/glue-script",
                bucket=bucket_name,
                key=_script_key,
                source=pulumi.FileAsset(str(_JOBS_DIR / "dataframe_job.py")),
                opts=self.opts(),
            )
        )
        self.glue_script_location: pulumi.Output[str] = _bucket.apply(
            lambda _b: f"s3://{_b}/{_script_key}"
        )

        self.outputs["layer/pandas/arn"] = self.layer.arn
        self.done()
