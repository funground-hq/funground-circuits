// Runs the package's tests inside Pyodide (Play's Python) under Node.
//   node run_tests.mjs [extra_test_file.py ...]     (extra files are for checking the runner itself)
// pytest is not in Pyodide's base, so a small stand-in covers what test_circuits.py, test_board.py and
// test_instruments.py use:
// approx (numbers), raises, importorskip (a module Pyodide lacks, such as funground, skips the test), mark.skipif,
// mark.xfail, mark.parametrize, plain @pytest.fixture functions, and the monkeypatch fixture (setattr, setenv, delenv,
// delitem).
// Any other fixture is reported as a failure rather than silently skipped. Needs no network.
// The engine is Repath unless FUNGROUND_CIRCUITS_ENGINE=native (FC-D-018): its WebAssembly, built by
// tools/repath/build_wasm.sh, is loaded from REPATH_WASM_DIR (default build/repath-wasm/node) and registered as the
// module repath_wasm, which is how Play would hand it to Python.
import { loadPyodide } from "pyodide";
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, "../..");
const py = await loadPyodide({ indexURL: path.join(here, "node_modules", "pyodide") });
const engine = process.env.FUNGROUND_CIRCUITS_ENGINE || "repath";
if (engine === "repath") {
  const dir = path.resolve(process.env.REPATH_WASM_DIR || path.join(repo, "build", "repath-wasm", "node"));
  py.registerJsModule("repath_wasm", createRequire(import.meta.url)(path.join(dir, "repath_wasm.js")));
}
py.globals.set("engine", engine);

// Pyodide has its own file system: copy the sources in (plain files, no __pycache__).
function copy(dir, into, only) {
  py.FS.mkdirTree(into);
  for (const name of fs.readdirSync(dir)) {
    const full = path.join(dir, name);
    if (fs.statSync(full).isDirectory()) { if (name !== "__pycache__") copy(full, `${into}/${name}`); }
    else if (name.endsWith(".py") && (!only || only.includes(name))) py.FS.writeFile(`${into}/${name}`, fs.readFileSync(full));
  }
}
copy(path.join(repo, "funground_circuits"), "/work/funground_circuits");
// Only these files: the others need ngspice, funground or a checkout, which Pyodide does not have.
const suites = ["test_circuits.py", "test_board.py", "test_instruments.py", "test_clock_domain.py",
                "test_lesson_11.py", "test_active_parts.py", "test_project_parts.py", "test_ultrasonic.py",
                "test_power_parts.py", "test_inductor.py", "test_motor.py", "test_modules.py", "test_rtc.py",
                "test_mpu6050.py", "test_oled.py", "test_lcd_backpack.py", "test_dht11.py", "test_slot_sensor.py",
                "test_line_sensor.py", "test_shift_register.py", "test_motor_driver.py", "test_stepper.py",
                "test_lcd.py", "test_i2c_lcd.py",
                "test_rotary_encoder.py", "test_ds18b20.py", "test_touch_plate.py", "test_four_digit_display.py", "test_pixel_ring.py", "test_card_lock.py", "test_ir_remote.py",
                "test_breadboard.py",
                "test_checks_breadboard.py",
                "test_built_breadboard.py",
                "test_on_purpose.py"];
copy(path.join(repo, "tests"), "/work/tests", [...suites, "clock_fake.py"]);   // the clock's test stand-in (FC-S-017)
py.FS.mkdirTree("/work/tests/firmware/arduino");                 // the compiled sketch the LCD tests run (FC-S-038)
py.FS.writeFile("/work/tests/firmware/arduino/hello_lcd.hex",
                fs.readFileSync(path.join(repo, "tests/firmware/arduino/hello_lcd.hex")));
for (const extra of process.argv.slice(2)) {
  py.FS.writeFile(`/work/tests/${path.basename(extra)}`, fs.readFileSync(extra));
  suites.push(path.basename(extra));
}
py.globals.set("suites", suites.map((s) => s.replace(/\.py$/, "")));

const code = `
import os, sys, types, traceback, itertools, builtins, inspect
sys.path[:0] = ["/work", "/work/tests"]
os.environ["FUNGROUND_CIRCUITS_ENGINE"] = engine

class approx:
    "pytest.approx for numbers: equal within rel (default 1e-6) or abs (default 1e-12), whichever is looser."
    def __init__(self, v, rel=None, abs=None):
        self.v, self.rel, self.abs = v, rel, abs
    def __eq__(self, o):
        rel = 1e-6 if self.rel is None and self.abs is None else (self.rel or 0)
        tol = max(rel * builtins.abs(self.v), 1e-12 if self.abs is None else self.abs)
        return builtins.abs(o - self.v) <= tol
    __hash__ = None

class raises:
    "pytest.raises as a context manager (match= checked with re.search)."
    def __init__(self, exc, match=None): self.exc, self.match = exc, match
    def __enter__(self): return self
    def __exit__(self, t, v, tb):
        if t is None: raise AssertionError(f"DID NOT RAISE {self.exc}")
        if not issubclass(t, self.exc): return False
        if self.match:
            import re
            assert re.search(self.match, str(v)), f"{str(v)!r} does not match {self.match!r}"
        return True

def skipif(cond, reason=""):
    return lambda f: (setattr(f, "_skip", reason or "skipif") if cond else None) or f

def xfail(cond=True, reason="", strict=False):
    "pytest.mark.xfail(condition, reason, strict): expected to fail; strict means a pass is a failure."
    return lambda f: (setattr(f, "_xfail", (reason or "xfail", strict)) if cond else None) or f

def parametrize(names, values, ids=None):
    names = [n.strip() for n in names.split(",")] if isinstance(names, str) else list(names)
    def deco(f):
        f._params = [dict(zip(names, v if len(names) > 1 else (v,))) for v in values]
        return f
    return deco

class MonkeyPatch:
    "The monkeypatch fixture's setattr, setenv, delenv and delitem, undone after the test."
    def __init__(self): self._undo = []
    def setattr(self, target, name, value):
        old = getattr(target, name); self._undo.append(lambda: setattr(target, name, old)); setattr(target, name, value)
    def _env(self, name):
        old = os.environ.get(name)
        self._undo.append(lambda: os.environ.__setitem__(name, old) if old is not None else os.environ.pop(name, None))
    def setenv(self, name, value): self._env(name); os.environ[name] = value
    def delenv(self, name, raising=True):
        if name not in os.environ and raising: raise KeyError(name)
        self._env(name); os.environ.pop(name, None)
    def delitem(self, mapping, name, raising=True):
        if name not in mapping:
            if raising: raise KeyError(name)
            return
        old = mapping[name]; self._undo.append(lambda: mapping.__setitem__(name, old)); del mapping[name]
    def undo(self):
        while self._undo: self._undo.pop()()

class Skip(Exception):
    "A test that cannot run here, as pytest.importorskip or a fixture says."

def importorskip(name):
    try:
        return __import__(name)
    except ImportError:
        raise Skip(f"no {name} here")

fixtures = {}
def fixture(f):
    "pytest.fixture, plain form only: a test's parameter of the same name gets what the function returns."
    fixtures[f.__name__] = f
    return f

pytest = types.ModuleType("pytest")
pytest.approx, pytest.raises, pytest.importorskip, pytest.fixture = approx, raises, importorskip, fixture
pytest.mark = types.SimpleNamespace(skipif=skipif, parametrize=parametrize, xfail=xfail)
sys.modules["pytest"] = pytest

passed, skipped, xfailed, failed = 0, 0, 0, []
for modname in suites:
    mod = __import__(modname)
    for name, fn in [(k, v) for k, v in vars(mod).items() if k.startswith("test_") and callable(v)]:
        cases = getattr(fn, "_params", [{}])
        for i, kw in enumerate(cases):
            label = f"{modname}::{name}" + (f"[{i}]" if "_params" in vars(fn) else "")
            if hasattr(fn, "_skip"): skipped += 1; continue
            try:
                mp = MonkeyPatch()
                given = dict(kw, monkeypatch=mp) if "monkeypatch" in inspect.signature(fn).parameters else kw
                given.update({p: fixtures[p]() for p in inspect.signature(fn).parameters
                              if p not in given and p in fixtures})
                missing = [p for p in inspect.signature(fn).parameters if p not in given]
                if missing: raise TypeError(f"fixtures not supported by the stand-in: {missing}")
                try:
                    fn(**given)
                finally:
                    mp.undo()
                if hasattr(fn, "_xfail") and fn._xfail[1]:
                    failed.append(f"FAIL {label}: passed, but marked xfail(strict): {fn._xfail[0]}")
                else:
                    passed += 1
            except Skip:
                skipped += 1
            except BaseException as e:
                if hasattr(fn, "_xfail") and isinstance(e, AssertionError):
                    xfailed += 1
                    continue
                tb = traceback.extract_tb(e.__traceback__)[-1]
                failed.append(f"FAIL {label}: {type(e).__name__}: {e} ({tb.filename.split('/')[-1]}:{tb.lineno})")
[print(line) for line in failed]
print(f"{passed} passed, {len(failed)} failed, {skipped} skipped, {xfailed} xfailed (engine: {engine})")
passed + len(failed) > 0 and not failed
`;
const ok = await py.runPythonAsync(code);
process.exit(ok ? 0 : 1);
