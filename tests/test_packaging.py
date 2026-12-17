"""FC-S-014: what goes into the published files. Each wheel carries its licence, and the Repath wheel the notices of
every crate built into it (tools/release/notices.py; the wheels workflow checks they are up to date)."""
from __future__ import annotations

import os
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
REPATH = REPO / "rust" / "funground_circuits_repath"


def test_the_repath_wheel_carries_the_repository_s_licence_unchanged():
    assert (REPATH / "LICENSE").read_bytes() == (REPO / "LICENSE").read_bytes()


def test_the_repath_wheel_lists_its_licence_and_the_crates_notices():
    project = tomllib.loads((REPATH / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "LGPL-2.1-only"
    assert project["license-files"] == ["LICENSE", "THIRD_PARTY_NOTICES.txt"]
    notices = (REPATH / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf-8")
    assert "repath-core 0.1.0 (MIT, vendored in third_party/repath)" in notices
    assert (REPO / "third_party" / "repath" / "LICENSE").read_text(encoding="utf-8").strip() in notices


def test_both_packages_say_the_same_licence_and_where_the_source_is():
    ours = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    repath = tomllib.loads((REPATH / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert ours["license"] == repath["license"]
    assert ours["urls"]["Source"] == repath["urls"]["Source"]


def test_funground_circuits_depends_on_the_repath_wheel_it_is_released_with():
    Requirement = pytest.importorskip("packaging.requirements").Requirement  # the parser pip uses
    ours = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    repath = tomllib.loads((REPATH / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    cargo = tomllib.loads((REPATH / "Cargo.toml").read_text(encoding="utf-8"))["package"]
    assert ours["version"] == repath["version"] == cargo["version"]
    (need,) = [Requirement(d) for d in ours["dependencies"] if d.startswith("funground-circuits-repath")]
    assert need.specifier.contains(repath["version"])


# --- the built files themselves (the wheels workflow sets FUNGROUND_CIRCUITS_DIST to the folder it built them in) ----

def _built():
    folder = os.environ.get("FUNGROUND_CIRCUITS_DIST")
    if not folder:
        pytest.skip("FUNGROUND_CIRCUITS_DIST is not set: the built files are checked by the wheels workflow")
    files = sorted(Path(folder).glob("*.whl")) + sorted(Path(folder).glob("*.tar.gz"))
    assert files, f"no wheel or sdist in {folder}"
    return files


def _names(file):
    if file.suffix == ".whl":
        with zipfile.ZipFile(file) as z:
            return z.namelist()
    with tarfile.open(file) as t:
        return t.getnames()


def test_every_built_file_carries_the_licence_and_repath_s_the_notices():
    for file in _built():
        bases = {Path(n).name for n in _names(file)}
        assert "LICENSE" in bases, f"{file.name} carries no LICENSE"
        if file.name.startswith("funground_circuits_repath-"):
            assert "THIRD_PARTY_NOTICES.txt" in bases, f"{file.name} carries no THIRD_PARTY_NOTICES.txt"
