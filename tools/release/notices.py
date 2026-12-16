"""Write the licence notices of every Rust crate built into the funground-circuits-repath wheel (FC-S-014).

The wheel is our LGPL code linked with Repath (MIT) and about twenty crates from crates.io, each under MIT, Apache-2.0
or similar. Those licences ask that their notices go with every copy, so the wheel carries this file beside its own
LICENSE (rust/funground_circuits_repath/pyproject.toml, license-files).

    python tools/release/notices.py           # rewrite rust/funground_circuits_repath/THIRD_PARTY_NOTICES.txt
    python tools/release/notices.py --check   # fail if it is out of date (the wheels workflow runs this)

It reads `cargo metadata` (Cargo.lock, --locked) and copies each crate's own licence files, found in its source folder
(or the nearest folder above it, for vendored Repath). It needs the crates downloaded: `cargo fetch --locked` first.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CRATE = REPO / "rust" / "funground_circuits_repath"
OUT = CRATE / "THIRD_PARTY_NOTICES.txt"
LICENCE_FILE = re.compile(r"^(licen[cs]e|copying|unlicense|notice)([-._].*)?$", re.IGNORECASE)


def linked_packages(meta):
    """Every package reached from the wheel's crate through normal (not dev-only) dependencies, but not itself."""
    nodes = {n["id"]: n for n in meta["resolve"]["nodes"]}
    root = meta["resolve"]["root"]
    seen, stack = set(), [root]
    while stack:
        pid = stack.pop()
        if pid in seen:
            continue
        seen.add(pid)
        for dep in nodes[pid]["deps"]:
            if any(kind["kind"] in (None, "normal") for kind in dep["dep_kinds"]):
                stack.append(dep["pkg"])
    packages = {p["id"]: p for p in meta["packages"]}
    return sorted((packages[pid] for pid in seen - {root}), key=lambda p: (p["name"], p["version"]))


def licence_files(package):
    """The package's licence files: in its own folder, or failing that the nearest folder above that has some."""
    folder = Path(package["manifest_path"]).parent
    for candidate in (folder, *folder.parents):
        found = sorted(f for f in candidate.iterdir() if f.is_file() and LICENCE_FILE.match(f.name))
        if found:
            return found
        if candidate == REPO:
            break
    raise SystemExit("no licence file found for %s %s in %s" % (package["name"], package["version"], folder))


def notices():
    meta = json.loads(subprocess.run(
        ["cargo", "metadata", "--format-version", "1", "--locked", "--manifest-path", str(CRATE / "Cargo.toml")],
        check=True, capture_output=True, text=True).stdout)
    parts = ["Third-party notices for funground-circuits-repath\n"
             "=================================================\n\n"
             "This wheel is funground-circuits-repath (LGPL-2.1-only, see LICENSE) built with the Rust crates below.\n"
             "Each crate's licence text follows, as its licence asks. Written by tools/release/notices.py from\n"
             "Cargo.lock; do not edit by hand.\n\n"]
    for p in linked_packages(meta):
        where = "vendored in third_party/repath" if p["source"] is None else "crates.io"
        parts.append("-" * 100 + "\n%s %s (%s, %s)\n" % (p["name"], p["version"], p.get("license") or "?", where))
        for f in licence_files(p):
            parts.append("\n--- %s ---\n\n%s\n" % (f.name, f.read_text(encoding="utf-8", errors="replace").strip()))
        parts.append("\n")
    return "".join(parts)


def main():
    text = notices()
    if "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            raise SystemExit("%s is out of date: run python tools/release/notices.py" % OUT.relative_to(REPO))
        print("notices up to date")
        return
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", OUT.relative_to(REPO))


if __name__ == "__main__":
    main()
