# Repath, vendored

| | |
|---|---|
| Upstream | https://github.com/Agustin-Delgado/repath |
| Commit | `748c75f6264613d9480d28c631a192cfcc84e3df` (12 Dec 2026), `version()` 0.1.0 |
| Licence | MIT (`LICENSE`, kept as it is) |
| Taken | the workspace `Cargo.toml` and `Cargo.lock`, `LICENSE`, `crates/repath-core`, `crates/repath-wasm` |
| Left out | `web/` (Repath's own app), `docs/`, `brand/`, the `tests` submodule (private upstream: `repath-sim/repath-tests`) |
| Changed | nothing. Every file here is byte for byte the upstream's at that commit. |

Why it is here: decision FC-D-012 (Lekhagar), for story S-457 (the Repath gate). funground-circuits' design note is
`docs/developer/Repath_Engine.md`.

To update: copy the same paths from a newer upstream commit, record the commit here, run the whole suite under both
engines (`docs/developer/Testing.md`), and say what changed in the pull request.

Build checks: `cargo test --manifest-path third_party/repath/Cargo.toml -p repath-core --lib --locked` runs the 286
unit tests that ship with the upstream. Its integration tests are named in `crates/repath-core/Cargo.toml`, but they
live in the private submodule, so `--lib` is needed.
