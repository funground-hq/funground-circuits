#!/usr/bin/env bash
# Builds Repath's WebAssembly from the vendored copy (third_party/repath, FC-D-012) with the pinned toolchain
# (rust-toolchain.toml, FC-D-013). FC-S-011, the Repath gate.
#   tools/repath/build_wasm.sh [out_dir]      default out_dir: build/repath-wasm
# Writes out_dir/node (for the Pyodide tests under Node) and out_dir/web (what Play would load).
# Needs: rustup (it reads rust-toolchain.toml), and wasm-bindgen-cli 0.2.126, the version Repath's Cargo.lock pins:
#   cargo install wasm-bindgen-cli --version 0.2.126 --locked
set -euo pipefail
repo="$(cd "$(dirname "$0")/../.." && pwd)"
out="${1:-$repo/build/repath-wasm}"
want="0.2.126"
have="$(wasm-bindgen --version | awk '{print $2}')"
if [ "$have" != "$want" ]; then
  echo "wasm-bindgen $want is needed (Repath's Cargo.lock pins it); found $have" >&2
  exit 1
fi
cd "$repo"
cargo build --manifest-path third_party/repath/Cargo.toml -p repath-wasm --release --target wasm32-unknown-unknown --locked
wasm="third_party/repath/target/wasm32-unknown-unknown/release/repath_wasm.wasm"
wasm-bindgen "$wasm" --target nodejs --out-dir "$out/node"
wasm-bindgen "$wasm" --target web --out-dir "$out/web"
echo "Play would download (gzip -9):"
for f in "$out/web/repath_wasm_bg.wasm" "$out/web/repath_wasm.js"; do
  printf '  %-40s %8d bytes\n' "$(basename "$f")" "$(gzip -9c "$f" | wc -c)"
done
