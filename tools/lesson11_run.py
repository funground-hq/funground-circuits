"""A recorded desktop run of lesson 11 (Measuring): the lesson's own sketch, driven as a learner would drive it, on a
real funground window (headless), with every reading the lesson promises checked on the bench. CIR-9.

    python tools/lesson11_run.py [--images docs/images] [--report docs/developer/runs/Lesson_11_desktop_run.md]

It runs examples/06_capacitor_scope.py at 60 frames a second of circuit time, moves the mouse and clicks where the
lesson says to (the voltmeter, the scope), pauses, and reads what the bench shows. tests/test_lesson_11_bench.py
runs it on every desktop CI (Linux and Windows) without the images; the report is what one run wrote.
"""
from __future__ import annotations

import os
import platform
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKETCH = ROOT / "examples" / "06_capacitor_scope.py"
FRAME = 1 / 60


@dataclass
class Step:
    what: str            # what the learner does or looks at
    lesson: str          # what the lesson says they will see
    bench: str           # what the bench showed
    ok: bool
    image: str = ""


def _si(value, unit):
    from funground_circuits.circuit import _si as si
    return si(value, unit)


def run(images=None, max_frames=900):
    """Drive the sketch through the lesson; return the steps. ``images``: a folder to save three frames in."""
    os.environ.setdefault("FUNGROUND_HEADLESS", "1")
    import funground as f
    from funground import api

    namespace = {"__name__": "__sketch__", "__file__": str(SKETCH)}
    steps: list[Step] = []
    mouse = {"mouse_x": 0, "mouse_y": 0, "is_mouse_pressed": False}

    def point(x, y, pressed=False):
        mouse.update(mouse_x=int(x), mouse_y=int(y), is_mouse_pressed=pressed)
        for name, value in mouse.items():
            setattr(f, name, value)                    # the bench reads f.mouse_x: a module value shadows the live one

    def save(name):
        if images is None:
            return ""
        path = Path(images) / name
        f.save(str(path))
        return path.name

    def script():
        c, bench = namespace["c"], namespace["bench"]
        bench.frame_seconds = FRAME
        point(0, 0)

        def until(t, image=None):
            """Run frames until circuit time ``t``. funground saves the frame drawn after save() is asked for, so an
            ``image`` is asked for just before the frame that reaches ``t``: it shows what the checks then read."""
            while c.time + FRAME < t - 1e-9:
                yield
            name = save(image) if image else ""
            while c.time < t - 1e-9:
                yield
            return name

        def check(what, lesson, shown, ok, image=""):
            steps.append(Step(what, lesson, shown, bool(ok), image))

        # 1. D9 HIGH: R1's current from D9 to A0; the voltmeter across R1 falls as C1 fills
        image = yield from until(1.0, "lesson11_run_1_high.png")
        flow = bench.result.flow("R1")
        check("1 s in, D9 HIGH: the way R1's current flows", "from D9 to A0", "from %s to %s" % (flow.source, flow.to),
              (flow.source, flow.to) == ("D9", "A0"))
        volts = bench.voltmeter.read(bench.result)
        check("1 s in: the voltmeter, + on D9, − on A0", "1.84 V", _si(volts, "V"), abs(volts - 1.84) < 0.02, image)

        # 2. Half a second after D9 goes LOW: the current turns round, 262 µA flows back. The sketch switches the pin
        #    at the first frame at or after 2 s, so "after D9 goes LOW" is measured from that frame
        while c["pin D9"].level:
            yield
        low = c.time - FRAME                                    # the frame that switched it started here
        yield from until(low + 0.5)
        flow = bench.result.flow("R1")
        check("0.5 s after D9 went LOW (at %.3f s): the way R1's current flows" % low, "from A0 to D9, 262 µA",
              "from %s to %s, %s" % (flow.source, flow.to, _si(flow.amps, "A")),
              (flow.source, flow.to) == ("A0", "D9") and abs(flow.amps - 262e-6) < 3e-6)
        image = yield from until(low + 0.65, "lesson11_run_2_low.png")
        volts = bench.voltmeter.read(bench.result)
        check("0.65 s after D9 went LOW: the voltmeter (the lesson's picture, at 2.65 s)", "−2.25 V",
              _si(volts, "V"), abs(volts + 2.25) < 0.02, image)

        # 3. Your turn: + on A0, − on GND. Click the left half (moves +), then the right half (moves −) until there
        def box(name):
            """Where the bench drew what ``name`` names: its card, or its symbol, pin or row beside the diagram."""
            return next(b for p, b in bench._targets() if getattr(p, "name", "voltmeter") == name)

        x, y, w, h = box("voltmeter")
        for lead, target, side in (("plus", "A0", x + w * 0.25), ("minus", "GND", x + w * 0.75)):
            for _ in range(len(bench.meter_nets())):
                if getattr(bench.voltmeter, lead) == target:
                    break
                point(side, y + h / 2, pressed=True)
                yield
                point(side, y + h / 2, pressed=False)
                yield
        meter = bench.voltmeter
        volts = meter.read(bench.result)
        check("Your turn: click the halves of the voltmeter's row to put + on A0, − on GND", "the voltmeter reads A0's voltage",
              "+ %s, − %s: %s (A0 is %s)" % (meter.plus, meter.minus, _si(volts, "V"), _si(bench.result.v("A0"), "V")),
              (meter.plus, meter.minus) == ("A0", "GND") and abs(volts - bench.result.v("A0")) < 1e-9)

        # 4. Measure the time constant: D9 HIGH again at 4 s; let A0 climb, pause, marker at the start, cursor 1 s on
        yield from until(5.6)
        bench.paused = True
        yield
        sx, sy, sw, sh = bench._scope_box
        last, seconds = bench.scope.last_time, bench.scope.seconds

        def x_of(t):
            return sx + 8 + (sw - 16) * (1 - (last - t) / seconds)

        point(x_of(4.0) + 1, sy + sh / 2, pressed=True)        # a pixel right of 4 s: where A0 starts to rise
        yield
        point(x_of(4.0) + 1, sy + sh / 2)
        yield
        start = bench.marker
        point(x_of(start + 1.0) + 0.5, sy + sh / 2)
        yield
        dt = bench.cursor - bench.marker
        here, there = bench.scope.at("A0", bench.cursor), bench.scope.at("A0", bench.marker)
        top = bench.result.v("D9") if bench.result.v("D9") > 4 else 4.995
        share = (here[1] - there[1]) / (top - there[1])
        check("Marker where A0 starts to rise, cursor at Δt about 1 s", "Δt 1 s; A0 has climbed 63 % of the way",
              "Δt %.2f s; A0 %s, ΔV %s: %.0f %% of the way" % (dt, _si(here[1], "V"), _si(here[1] - there[1], "V"),
                                                                100 * share),
              abs(dt - 1.0) < 0.03 and abs(share - 0.632) < 0.02)
        steps[-1].image = save("lesson11_run_3_cursor.png")   # paused: the next frame shows the same
        yield

        # 5. Point at C1: its note ends by saying no rating is known
        x, y, w, h = box("C1")
        point(x + w / 2, y + h / 3)
        yield
        note = bench.result.explain("C1")
        check("Point at C1", "No rating is known for C1 ...", note[note.find("No rating"):][:60] + "...",
              bench.hover is not None and bench.hover.name == "C1" and "No rating is known for C1" in note)

    driver = {"script": None, "done": False}
    original = f.run

    def harness_run(**_):
        draw = namespace["draw"]

        def drive():
            if driver["done"]:
                return
            if driver["script"] is None:
                driver["script"] = script()
            try:
                next(driver["script"])
            except StopIteration:
                driver["done"] = True
                return
            draw()

        namespace["draw"] = drive
        api.active_sketch().run_namespace(namespace, fps=1000, max_frames=max_frames)

    f.run = harness_run
    try:
        exec(compile(SKETCH.read_text(encoding="utf-8"), str(SKETCH), "exec"), namespace)
    finally:
        f.run = original
        for name in mouse:
            f.__dict__.pop(name, None)
    if not driver["done"]:
        steps.append(Step("the whole run", "every step reached", "stopped after %d frames" % max_frames, False))
    return steps


def report(steps, images_folder="../../images"):
    import funground
    import funground_circuits
    from funground_circuits import engines
    lines = ["# Lesson 11, a recorded desktop run", "",
             "Written by `tools/lesson11_run.py` (CIR-9): the lesson's sketch, `examples/06_capacitor_scope.py`, "
             "driven as a learner would, with every reading the lesson promises checked on the bench.", "",
             "| | |", "|---|---|",
             "| where | %s %s, Python %s, headless window (SDL dummy driver) |" % (platform.system(), platform.machine(),
                                                                             platform.python_version()),
             "| funground | %s |" % getattr(funground, "__version__", "?"),
             "| funground-circuits | %s, engine: %s |" % (getattr(funground_circuits, "__version__", "?"),
                                                        engines.make().name),
             "| frames | 60 a second of circuit time |", "",
             "| Step | The lesson says | The bench showed | |", "|---|---|---|---|"]
    for s in steps:
        lines.append("| %s | %s | %s | %s |" % (s.what, s.lesson, s.bench, "pass" if s.ok else "**FAIL**"))
    lines += ["", "%d of %d steps pass." % (sum(s.ok for s in steps), len(steps)), ""]
    for s in steps:
        if s.image:
            lines += ["**%s**" % s.what, "", "![%s: %s](%s/%s)" % (s.what, s.bench, images_folder, s.image), ""]
    lines += ["Not covered here: lesson 11 in a real browser, in funground Play. That needs circuits in Play (CIR-1, "
              "FC-S-002), which is blocked. The same checks without the drawing run in Pyodide under Node "
              "(`tests/test_lesson_11.py`, `tools/pyodide/run_tests.mjs`)."]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    args = sys.argv[1:]
    images = args[args.index("--images") + 1] if "--images" in args else None
    out = args[args.index("--report") + 1] if "--report" in args else None
    found = run(images)
    text = report(found)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    print(text)
    sys.exit(0 if all(s.ok for s in found) else 1)
