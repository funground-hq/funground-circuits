# Releasing to PyPI

*FC-S-014. Prepared 16 Dec 2026; the maintainer asked for 0.1.0 to be published ("Publish and merge", 16 Dec). An
upload still needs the maintainer's one-time set-up on PyPI and their approval of each run (below).*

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

## Decided for 0.1.0

1. **Versions.** Both packages `0.1.0`. `tests/test_packaging.py` checks that the two `pyproject.toml` files and
   `Cargo.toml` agree.
2. **The dependency.** `funground-circuits` depends on `funground-circuits-repath>=0.1,<0.2`, so
   `pip install funground-circuits` gives a working circuit with no Rust. CI builds Repath from the same commit and
   installs it first, so this never waits on PyPI.
3. **The licence.** LGPL-2.1-only for both, matching funground; Repath keeps its MIT notice (FC-D-001,
   the maintainer, 16 Dec).

## Publish

`wheels.yml` has a `publish` job. It runs only for a run started by hand, after every build and test job has
passed, and only once approved in the GitHub environment `pypi`. It downloads all the files and uploads them with
`pypa/gh-action-pypi-publish` (pinned by commit, v1.14.3), using **PyPI trusted publishing**: PyPI trusts this
repository, this workflow file and that environment, and gives the run a short-lived token. No secret is stored.

**Set up once, by the maintainer** (this cannot be done from a coding session), in this order:

1. On GitHub, in this repository: Settings, Environments, `pypi` (GitHub made it on the first run, with no rules;
   otherwise New environment). Add yourself as a **required reviewer**, so that every upload waits for your approval.
   This comes first: once PyPI trusts the environment, any run that reaches it uploads unless a reviewer stops it.
2. On pypi.org, signed in as the account that owns `funground`: Account settings, Publishing, *Add a new pending
   publisher*, once for each name, `funground-circuits` and `funground-circuits-repath`:
   owner `funground-hq`, repository `funground-circuits`, workflow `wheels.yml`, environment `pypi`.

The publish job runs only for a run started by hand **on `main`**, and a run waiting for approval is never cancelled
by a newer one.

**Each release:** Actions, "wheels", Run workflow on `main`. When the builds pass, approve the `publish` job.
PyPI never takes the same version twice, so a new release first raises both versions.

An API token kept as a secret in the `pypi` environment would also work, but it is a long-lived secret to rotate.
Optionally, try it first on TestPyPI (the same steps on test.pypi.org, with `repository-url` set on the publish step).

## After publishing

- The README's install section loses the `maturin build` lines: `pip install funground-circuits` is enough.
- The learners' install (`docs/learn/README.md`, "not on PyPI yet") becomes `pip install "funground-circuits[bench]"`.
- The README's Install section, and the message `funground_circuits/repath_engine.py` gives when Repath is missing
  ("not on PyPI yet"), say `pip install funground-circuits-repath` instead.
- The CHANGELOG's 0.1.0 heading gets its date.
