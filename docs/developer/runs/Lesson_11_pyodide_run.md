# Lesson 11, a recorded Pyodide run

CIR-9: lesson 11's checks run in **Pyodide**, the Python that runs in a browser (and that funground Play uses), here
headless under Node. `tests/test_lesson_11.py` checks every reading the lesson promises: R1's arrow turning round,
262 µA flowing back, the voltmeter at 3.03, 1.84 and 0.68 V, −2.25 V at 2.65 s, A0 at 3.16 V after one time
constant, 0.47 s with 4700 Ω, the scope cursor, a floating lead reading nothing, and "No rating is known for C1". The
drawn bench is not in Pyodide; [the desktop run](Lesson_11_desktop_run.md) covers it.

| | |
|---|---|
| where | Linux x86_64, Node v22.23.5, Pyodide 314.0.8 (npm), headless |
| how | `node tools/pyodide/run_tests.mjs`: test_circuits, test_board, test_instruments, test_clock_domain and test_lesson_11 |
| Repath | its WebAssembly, built by `tools/repath/build_wasm.sh` (wasm-bindgen 0.2.126) |

| Engine | Result |
|---|---|
| Repath (the default, as Play would use it) | 73 passed, 0 failed, 8 skipped, 1 xfailed |
| native (the spike's solver) | 76 passed, 0 failed, 6 skipped, 0 xfailed |

All 11 of lesson 11's tests passed with both engines (the runner prints a line only for a failure). The skips are
tests that need funground or a checkout, which Pyodide does not have. CI runs the same, on every pull request to main
(the `pyodide` job).

**Pending:** lesson 11 in a real browser, in funground Play, waits for circuits in Play (CIR-1, FC-S-002), which is
blocked.
