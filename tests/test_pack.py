"""`synthetic-cohort pack`: same bytes every time, and what is inside is what the manifest says."""

from __future__ import annotations

import gzip
import hashlib
import json
import tarfile
from pathlib import Path

import pytest

import synthetic_cohort
from synthetic_cohort._manifest import members_entry, sha256_file
from synthetic_cohort.cli import main
from synthetic_cohort.pack import pack, package_name


def test_packing_twice_gives_identical_bytes(tmp_path: Path) -> None:
    first, first_sum = pack(tmp_path / "a")
    second, second_sum = pack(tmp_path / "b")
    assert first.read_bytes() == second.read_bytes()
    assert first_sum.read_bytes() == second_sum.read_bytes()


def test_checksum_file_is_sha256sum_format(tmp_path: Path) -> None:
    archive, checksum = pack(tmp_path)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    assert checksum.name == f"{archive.name}.sha256"
    assert checksum.read_text() == f"{digest}  {archive.name}\n"


def test_gzip_header_and_tar_entries_are_fixed(tmp_path: Path) -> None:
    archive, _ = pack(tmp_path)
    assert archive.read_bytes()[4:8] == b"\x00\x00\x00\x00"  # gzip mtime
    with tarfile.open(archive) as tar:
        infos = tar.getmembers()
    root = package_name()
    bundles = sorted(synthetic_cohort.manifest()["files"])
    assert [i.name for i in infos] == [
        root,
        f"{root}/bundles",
        *(f"{root}/bundles/{name}" for name in bundles),
        f"{root}/manifest.json",
        f"{root}/members.json",
    ]
    assert {(i.mtime, i.uid, i.gid, i.uname, i.gname) for i in infos} == {(0, 0, 0, "", "")}
    assert {i.mode for i in infos if i.isfile()} == {0o644}
    assert {i.mode for i in infos if i.isdir()} == {0o755}


def test_contents_match_the_manifest(tmp_path: Path) -> None:
    archive, _ = pack(tmp_path)
    root = package_name()
    manifest = synthetic_cohort.manifest()
    with tarfile.open(archive) as tar:
        files = {i.name: tar.extractfile(i) for i in tar.getmembers() if i.isfile()}
        assert set(files) == {
            f"{root}/manifest.json",
            f"{root}/members.json",
            *(f"{root}/bundles/{name}" for name in manifest["files"]),
        }
        for name, entry in manifest["files"].items():
            handle = files[f"{root}/bundles/{name}"]
            assert handle is not None
            data = handle.read()
            assert hashlib.sha256(data).hexdigest() == entry["sha256"]
            assert len(data) == entry["bytes"]
        members_handle = files[f"{root}/members.json"]
        manifest_handle = files[f"{root}/manifest.json"]
        assert members_handle is not None
        assert manifest_handle is not None
        members_copy = tmp_path / "members.json"
        members_copy.write_bytes(members_handle.read())
        assert members_entry(members_copy) == manifest["members"]
        assert json.loads(manifest_handle.read()) == manifest


def test_packed_files_are_the_committed_files(tmp_path: Path) -> None:
    archive, _ = pack(tmp_path)
    with gzip.open(archive) as gz, tarfile.open(fileobj=gz) as tar:
        handle = tar.extractfile(f"{package_name()}/members.json")
        assert handle is not None
        assert hashlib.sha256(handle.read()).hexdigest() == sha256_file(
            Path(synthetic_cohort.bundle_dir()).parent / "members.json"
        )


def test_cli_pack_prints_both_paths(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["pack", "--out", str(tmp_path)]) == 0
    name = f"{package_name()}.tar.gz"
    assert capsys.readouterr().out.splitlines() == [
        str(tmp_path / name),
        str(tmp_path / name) + ".sha256",
    ]
