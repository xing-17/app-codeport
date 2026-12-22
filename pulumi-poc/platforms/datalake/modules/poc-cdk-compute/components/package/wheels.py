import hashlib
import shutil
import zipfile
from pathlib import Path

from workspace import PackageStore, PYPIWheel

from ...spec import WHEELS


def fetch_wheels(
    py_version: str,
    platform: str,
    tag: str,
) -> list[Path]:
    """
    Wheels of `WHEELS` for one Python and platform, fetched into the shared PackageStore
    (`.store/`, needs internet the first time) and returned sorted by file name.

    """
    _store = PackageStore.load()
    _files: list[Path] = []
    for _package, _version in WHEELS.items():
        _item = _store.add(
            PYPIWheel(
                name=f"{_package}-{_version or 'latest'}-py{py_version.replace('.', '')}-{tag}",
                package=_package,
                version=_version,
                py_version=py_version,
                platform=platform,
            )
        )
        _files.extend(_store.resolve(_item.key).glob("*.whl"))
    return sorted(_files)


def build_layer_zip(
    wheels: list[Path],
    dest_dir: Path,
) -> Path:
    """
    Lambda layer zip with every wheel unpacked under `python/`. The file name carries a hash of
    the wheel names, and entries have fixed timestamps, so the same wheels give the same zip
    and CDK sees no change.

    """
    _wheels: list[Path] = sorted(wheels, key=lambda _w: _w.name)
    _digest = hashlib.sha256("\n".join(_w.name for _w in _wheels).encode()).hexdigest()[:12]
    dest_dir.mkdir(parents=True, exist_ok=True)
    _dest: Path = dest_dir / f"layer-{_digest}.zip"
    if _dest.exists():
        return _dest

    _tmp: Path = _dest.with_suffix(".tmp")
    with zipfile.ZipFile(_tmp, "w", zipfile.ZIP_DEFLATED) as _out:
        for _wheel in _wheels:
            with zipfile.ZipFile(_wheel) as _src:
                for _info in sorted(_src.infolist(), key=lambda _i: _i.filename):
                    if _info.is_dir():
                        continue
                    _entry = zipfile.ZipInfo(
                        f"python/{_info.filename}", date_time=(1980, 1, 1, 0, 0, 0)
                    )
                    _entry.compress_type = zipfile.ZIP_DEFLATED
                    _entry.external_attr = 0o644 << 16
                    _out.writestr(_entry, _src.read(_info))
    _tmp.replace(_dest)
    return _dest


def build_glue_bundle(
    wheels: list[Path],
    script: Path,
    dest_dir: Path,
) -> Path:
    """
    Directory laid out as the Glue files appear in the bucket: `dataframe_job.py` and
    `wheels/*.whl`. The directory name carries a hash of the wheel names and the script,
    so the same inputs give the same directory.

    """
    _digest = hashlib.sha256(
        "\n".join(_w.name for _w in sorted(wheels, key=lambda _w: _w.name)).encode()
        + script.read_bytes()
    ).hexdigest()[:12]
    _dest: Path = dest_dir / f"glue-{_digest}"
    if _dest.exists():
        return _dest

    _tmp: Path = _dest.with_suffix(".tmp")
    shutil.rmtree(_tmp, ignore_errors=True)
    (_tmp / "wheels").mkdir(parents=True)
    shutil.copy2(script, _tmp / script.name)
    for _wheel in wheels:
        shutil.copy2(_wheel, _tmp / "wheels" / _wheel.name)
    _tmp.replace(_dest)
    return _dest
