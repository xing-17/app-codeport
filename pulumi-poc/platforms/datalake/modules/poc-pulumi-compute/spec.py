# Every account gets the same functions and jobs, so the settings live in code, not in account.yml

# Each number is one pipeline: lambda `<prefix>-<n>` -> glue job `<prefix>-job-<n>`, in state machine `<prefix>-states-<n>`
PIPELINES: tuple[int, ...] = (1, 2)

# pandas and what it needs at runtime; PackageStore fetches one wheel per entry, no dependency resolution
# `None` takes the latest version the target Python supports
WHEELS: dict[str, str | None] = {
    "pandas": "3.1.2",
    "numpy": None,
    "python-dateutil": "4.0.0",
    "tzdata": "2026.6",
}

# Lambda runs on arm64; Glue workers are x86_64, so the same package is a different wheel
LAMBDA_ARCH: str = "arm64"
LAMBDA_PLATFORM: str = "manylinux_2_28_aarch64"

GLUE_VERSION: str = "5.0"
GLUE_PY_VERSION: str = "3.11"
GLUE_PLATFORM: str = "manylinux_2_28_x86_64"

# Where the module puts its files in the poc-pulumi-bucket bucket
ARTIFACT_PREFIX: str = "artifacts"
