"""Run an example sketch with no window for some frames and save its last frame as a PNG (for the docs).

    FUNGROUND_HEADLESS=1 python tools/screenshot.py examples/02_bench_led.py docs/images/bench_led.png 60 [setup code]

The optional last argument is Python run after the sketch's setup, to put the bench in a state worth showing (a knob
turned, a button held). The sketch file itself is not changed.
"""
import os
import sys

os.environ.setdefault("FUNGROUND_HEADLESS", "1")
import funground as f  # noqa: E402

sketch, out, frames = sys.argv[1], sys.argv[2], int(sys.argv[3])
extra = sys.argv[4] if len(sys.argv) > 4 else ""
namespace = {"__name__": "__sketch__", "__file__": sketch}
original_run = f.run


def harness_run(**_):
    draw = namespace["draw"]
    setup = namespace.get("setup")
    done = {"extra": False}

    def setup_then_extra():
        if setup:
            setup()

    def draw_then_save():
        if not done["extra"] and extra:
            exec(extra, namespace)
            done["extra"] = True
        draw()
        if f.frame_count >= frames - 1:
            f.save(out)

    namespace["setup"], namespace["draw"] = setup_then_extra, draw_then_save
    from funground import api
    api.active_sketch().run_namespace(namespace, fps=1000, max_frames=frames)


f.run = harness_run
sys.path.insert(0, os.path.dirname(os.path.abspath(sketch)))
exec(compile(open(sketch, encoding="utf-8").read(), sketch, "exec"), namespace)
print("saved", out)
