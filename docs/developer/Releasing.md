# Releasing to PyPI

*FC-S-014. Prepared 16 Dec 2026; **nothing is published**. Publishing is the maintainer's step (funground-sdlc § 6:
publishing is never done without the maintainer).*

## What a release publishes

| Package | Files | Who installs it |
|---|---|---|
| `funground-circuits` | one pure-Python wheel (`py3-none-any`) and an sdist | everyone |
| `funground-circuits-repath` (FC-D-014) | abi3 wheels for CPython 3.10 and later: Linux x86_64 and aarch64 (manylinux2014), Windows x64, macOS universal2; an sdist that builds from source with Rust | everyone on a computer; Play uses Repath's WebAssembly instead |

Both names were free on PyPI on 16 Dec 2026. `funground` itself is on PyPI (0.2.0), so the maintainer's account
exists.

Each Repath wheel carries `LICENSE` (LGPL-2.1-only, the repository's) and `THIRD_PARTY_NOTICES.txt`: the licence
text of every Rust crate built in, Repath's MIT among them, as those licences ask. `tools/release/notices.py` writes
the notices from `Cargo.lock`. The wheels workflow fails if they are out of date, and `tests/test_packaging.py` checks
the licence files are listed.

## Build (anyone)

The **wheels** workflow (`.github/workflows/wheels.yml`) builds every file, installs each wheel with
funground-circuits on its own platform, runs the suite there, and keeps the files as the run's artifacts. Run it from
Actions, "wheels", Run workflow. GitHub offers that button only once the file is on `main`. Before then, it runs on a
pull request that changes the release tooling.

On a Linux computer, the same Linux wheel:

```
python -m pip install maturin==1.16.0 ziglang==0.17.1 build==1.6.1
cargo fetch --locked --manifest-path rust/funground_circuits_repath/Cargo.toml
python tools/release/notices.py --check
maturin build --release --locked --zig --compatibility manylinux2014 -m rust/funground_circuits_repath/Cargo.toml -o dist
maturin sdist -m rust/funground_circuits_repath/Cargo.toml -o dist
python -m build -o dist .
```

## Before the first release (decisions)

1. **Versions.** Proposed: both packages `0.1.0` (today `0.1.0.dev0` and `0.0.1`).
2. **The dependency.** Once `funground-circuits-repath` is on PyPI, `funground-circuits` should depend on it
   (`dependencies = ["funground-circuits-repath>=0.1,<0.2"]`), so `pip install funground-circuits` gives a working
   circuit with no Rust. Not done yet: until the wheel is published, that line would make every install fail.
3. **The licence.** Both packages say LGPL-2.1-only (FC-D-001, applied provisionally on 15 Dec, still pending).
   Publishing makes the licence public on PyPI, so decide FC-D-001 first.

## Publish (the maintainer)

**Credentials missing today:** this repository has no PyPI credential of any kind. Either of these is enough:

- **Recommended: PyPI trusted publishing** (no secret stored anywhere). On pypi.org, under the account that owns
  `funground`, add a *pending publisher* for each name: owner `funground-hq`, repository `funground-circuits`,
  workflow `wheels.yml`, environment `pypi`. On GitHub, create the environment `pypi` in this repository's settings,
  with the maintainer as required reviewer. Then a `publish` job is added to `wheels.yml`: it downloads the artifacts
  and runs `pypa/gh-action-pypi-publish` (pinned by commit) with `id-token: write`, only for a run started by hand
  and approved in the `pypi` environment.
- An API token per project, kept as a GitHub secret `PYPI_API_TOKEN` in the same `pypi` environment. It works, but
  is a long-lived secret to rotate.

Optionally, first publish to TestPyPI (the same steps on test.pypi.org) and install from there on a clean Windows
machine.

## After publishing

- The README's install section loses the `maturin build` lines: `pip install funground-circuits` is enough.
- The parked copies in funground are cleaned up on 6 Jan 2027 as planned (lekhagar `handoff-fc-circuits.md`).
