"""`synthetic-cohort pack`: the release package for consumers that are not Python.

One `.tar.gz` of `bundles/`, `members.json` and `manifest.json`, and a `.sha256` file beside it.
The same data gives the same bytes: entries are sorted, and owner, group and mtime are fixed, as
is the gzip header. Packing only copies committed files; it never changes the data.
"""

from __future__ import annotations

import gzip
import io
import tarfile
from importlib.metadata import version
from pathlib import Path

from synthetic_cohort._manifest import sha256_file
from synthetic_cohort._paths import BUNDLE_DIR, MANIFEST, MEMBERS

_FILE_MODE = 0o644
_DIR_MODE = 0o755


def package_name() -> str:
    """`synthetic-cohort-<version>`: the archive's file stem and its one top-level folder."""
    return f"synthetic-cohort-{version('synthetic-cohort')}"


def _members(root: str) -> list[tuple[str, Path | None]]:
    """(archive path, source file) in a fixed order; a folder has no source."""
    entries: list[tuple[str, Path | None]] = [(root, None), (f"{root}/bundles", None)]
    entries += [(f"{root}/bundles/{p.name}", p) for p in sorted(BUNDLE_DIR.glob("*.json"))]
    entries += [(f"{root}/manifest.json", MANIFEST), (f"{root}/members.json", MEMBERS)]
    return entries


def _tar_bytes(root: str) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.GNU_FORMAT) as tar:
        for name, source in _members(root):
            info = tarfile.TarInfo(name)
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            if source is None:
                info.type = tarfile.DIRTYPE
                info.mode = _DIR_MODE
                tar.addfile(info)
            else:
                info.mode = _FILE_MODE
                info.size = source.stat().st_size
                with source.open("rb") as f:
                    tar.addfile(info, f)
    return buffer.getvalue()


def pack(out_dir: Path) -> tuple[Path, Path]:
    """Write the archive and its checksum file into `out_dir`; return both paths."""
    root = package_name()
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / f"{root}.tar.gz"
    # An empty name and mtime 0 keep the file name and the clock out of the gzip header.
    with (
        archive.open("wb") as raw,
        gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as gz,
    ):
        gz.write(_tar_bytes(root))
    checksum = out_dir / f"{archive.name}.sha256"
    # The `sha256sum -c` format: hash, two spaces, file name.
    checksum.write_text(f"{sha256_file(archive)}  {archive.name}\n")
    return archive, checksum
