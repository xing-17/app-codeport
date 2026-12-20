"""Build the pure-Python Lambda ZIP asset using pinned SDK dependencies.

Run with the project's virtualenv: python build_lambda.py
Paths are relative to this script, not the caller's working directory.
"""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
HANDLERS = ROOT / "backend" / "malware_protection" / "handlers"
REQUIREMENTS = ROOT / "requirements-lambda.txt"
ASSET = ROOT / ".build" / "delete_infected"


def source_digest() -> str:
    digest = hashlib.sha256(REQUIREMENTS.read_bytes())
    digest.update(Path(__file__).read_bytes())
    for source in sorted(HANDLERS.glob("*.py")):
        digest.update(source.name.encode())
        digest.update(source.read_bytes())
    return digest.hexdigest()


def main() -> None:
    if ASSET.exists():
        shutil.rmtree(ASSET)
    ASSET.mkdir(parents=True)
    try:
        subprocess.run([
            sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
            "--no-compile", "--only-binary=:all:", "--platform", "manylinux2014_x86_64",
            "--implementation", "cp", "--python-version", "3.13", "--abi", "cp313",
            "--target", str(ASSET), "-r", str(REQUIREMENTS),
        ], check=True)
        for source in HANDLERS.glob("*.py"):
            shutil.copyfile(source, ASSET / source.name)
        (ASSET / "build-manifest.json").write_text(json.dumps({"source_sha256": source_digest()}))
    except Exception:
        shutil.rmtree(ASSET)
        raise
    print(f"Built Lambda asset: {ASSET}")


if __name__ == "__main__":
    main()
