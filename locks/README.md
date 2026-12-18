# Locked environment (S-488)

The circuits environment on the maintainer's machine, made from the hash-locked `dev.lock.txt`, so circuits' tests
run locally before a merge ask. funground keeps the core, solid and integrated locks in its own `locks/`. CI does not
use this file. Python 3.14, Windows x86_64.

It holds funground-circuits `[dev,bench]`, the Repath engine, and funground-solid's own requirements for the night
light's case. `pins.txt` holds versions on purpose: funground's own dependencies at the versions funground's CI tests
with (a copy of the first block of funground's `tests/constraints.txt`: keep the two equal), the test tools, and
manifold3d and numpy at the solid lock's versions.

**The Repath wheel** is not on PyPI. It comes from this repository's wheels workflow run on `main`'s code (D-235;
publishing skipped), checked against the run's recorded digest, and kept in `%APPDATA%\funground\tools\wheels`. The lock
holds its hash, so pip refuses any other file. A new Repath means a new wheel and a remade lock.

## Make the environment

From this repository's folder, with Python 3.14's own `python.exe`:

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install --require-hashes --only-binary :all: --no-deps --find-links %APPDATA%\funground\tools\wheels -r locks\dev.lock.txt
.venv\Scripts\python.exe -m pip install --no-deps -e ..\playground -e ..\playground\solid -e .
.venv\Scripts\python.exe -m pip check
.venv\Scripts\python.exe -m pytest -q --timeout=60
```

funground and funground-solid come from funground's checkout (`..\playground`), editable, with `--no-deps`.

## Remake the lock

Edit `dev.in` or `pins.txt`, then from `locks\`:

```
uv pip compile dev.in --generate-hashes --no-build --find-links %APPDATA%\funground\tools\wheels --python-version 3.14 --python-platform x86_64-pc-windows-msvc --no-emit-package funground --no-emit-package funground-circuits -o dev.lock.txt
```

`--no-build` resolves from wheels only and installs nothing, so the new lock can be read before anything is installed.
Add `--system-certs` if uv cannot verify PyPI's certificate on this connection.
