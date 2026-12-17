"""FC-S-017: a circuit stepped by the shared simulation clock (ADR-P2). The frame decides how many steps run, never how
long a step is, so a circuit's answer no longer depends on the frame rate (risk R3).

The clock here is tests/clock_fake.py, a stand-in that follows ADR-P2 §§ 2-3; funground core writes the real one."""
from __future__ import annotations

import random

import pytest

import funground_circuits as circuits
from funground_circuits.domain import CircuitDomain

from clock_fake import FakeClock

H = 1 / 60


def rc():
    c = circuits.Circuit("rc")
    c.battery("p", "GND", 5.0)
    c.resistor("p", "a", 10_000)
    c.capacitor("a", "GND", 47e-6)                   # τ = 0.47 s: still charging at 2 s
    return c


def nano_pwm():
    c = circuits.Circuit("pwm")
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "A0", 10_000)
    c.capacitor("A0", "GND", 10e-6)
    nano.analog_write(9, 64)
    return nano


def uno_pwm():
    c = circuits.Circuit("pwm on an uno")
    uno = circuits.Uno(c)
    c.resistor("D9", "A0", 10_000)
    c.capacitor("A0", "GND", 10e-6)
    uno.analog_write(9, 64)
    uno.write(13, True)                                # the L light's buffer follows pin 13 every step too
    return uno


def record(source, frames):
    """Run ``source`` on the fake clock through ``frames`` (seconds each) and keep each step's published values."""
    seen = {}
    clock = FakeClock(H)
    domain = CircuitDomain(source)
    domain.on_step = lambda result: seen.__setitem__(clock.n, domain.publish())
    clock.add(domain)
    for dt in frames:
        clock.tick(dt)
    return seen


def frames_at(fps, seconds=2.2):
    return [1 / fps] * round(seconds * fps)


def jittery(seconds=2.2, seed=7):
    rng, out, total = random.Random(seed), [], 0.0
    while total < seconds:
        dt = rng.uniform(0.004, 0.05)
        out.append(dt)
        total += dt
    return out


# --- the domain ---------------------------------------------------------------------------------------------------

def test_a_circuit_lands_exactly_on_the_clock_s_time_and_never_goes_back():
    c = rc()
    d = CircuitDomain(c)
    for n in range(1, 31):
        d.advance_to(n * H)
        assert c.time == d.t == n * H                  # the clock's n × h, not a sum of steps
    with pytest.raises(ValueError, match="only goes forward"):
        d.advance_to(10 * H)


def test_publish_gives_one_si_value_per_quantity_and_the_time():
    c = rc()
    d = CircuitDomain(c)
    d.advance_to(0.5)
    out = d.publish()
    assert out["time"] == 0.5
    r = d.result
    assert out["net.a.volts"] == pytest.approx(r.v("a"))
    assert out["R1.amps"] == pytest.approx(r.amps("R1"))
    assert out["R1.volts"] * out["R1.amps"] == pytest.approx(out["R1.watts"])
    assert all(isinstance(v, float) for v in out.values())


def test_a_circuit_that_cannot_be_solved_publishes_only_the_time_never_a_stale_value():
    c = circuits.Circuit("no ground")
    c.battery("p", "n", 5.0)
    c.resistor("p", "n", 1000)                        # nothing joined to GND: no voltage can be named
    d = CircuitDomain(c)
    d.advance_to(H)
    assert d.publish() == {"time": H}


# --- the frame rate no longer sets the answer (ADR-P2's servo criterion 1, for a circuit) -------------------------

@pytest.mark.parametrize("make", [rc, nano_pwm, uno_pwm], ids=["rc", "pwm into rc", "pwm into rc on an uno"])
def test_the_same_steps_give_the_same_values_at_any_frame_rate(make):
    runs = [record(make(), frames) for frames in
            (frames_at(30), frames_at(60), frames_at(144), jittery(), jittery(seed=11))]
    n = round(2.0 / H)                                 # step 120: t = 2 s
    for run in runs:
        assert n in run
    first = runs[0][n]
    for run in runs[1:]:
        assert run[n].keys() == first.keys()
        for name, value in first.items():
            assert run[n][name] == pytest.approx(value, abs=1e-9), name


# --- the clock's rules, as the bench sees them (ADR-P2 §§ 2-3) ------------------------------------------------------

def test_a_long_frame_runs_eight_steps_and_drops_the_rest():
    clock = FakeClock(H)
    clock.add(CircuitDomain(rc()))
    steps, _ = clock.tick(1.0)
    assert steps == 8 and clock.n == 8
    assert clock.dropped_seconds == pytest.approx(1.0 - 8 * H)


def test_sixty_frames_of_a_sixtieth_are_sixty_steps():
    clock = FakeClock(H)
    clock.add(CircuitDomain(rc()))
    assert sum(clock.tick(H)[0] for _ in range(60)) == 60


def test_paused_nothing_moves_and_a_single_step_still_does():
    c = rc()
    clock = FakeClock(H)
    clock.add(CircuitDomain(c))
    clock.tick(0.1)
    clock.pause()
    before = c.time
    assert clock.tick(0.5) == (0, 1.0)
    assert c.time == before
    clock.step()
    assert c.time == clock.t == before + H


# --- the bench with the clock ---------------------------------------------------------------------------------------

def test_the_bench_runs_fixed_steps_and_the_scope_samples_every_one():
    pytest.importorskip("funground")
    from funground_circuits.bench import Bench

    clock = FakeClock(H)
    bench = Bench(rc(), scope=["a"], scope_seconds=2, clock=clock)
    bench.update(1 / 20)                               # a 1/20 s frame: three steps of 1/60 s
    assert clock.n == 3
    assert len(bench.scope._points["a"]) == 3
    assert bench.circuit.time == 3 * H
    bench.step()
    assert clock.n == 4 and bench.circuit.time == 4 * H


def test_without_a_clock_the_bench_is_as_before():
    pytest.importorskip("funground")
    from funground_circuits.bench import Bench

    bench = Bench(rc())
    assert bench.clock is None and bench.domain is None
    with pytest.raises(ValueError, match="shared clock"):
        bench.step()


def test_with_a_clock_the_bench_shows_the_clock_s_pause_whoever_set_it():
    pytest.importorskip("funground")
    from funground_circuits.bench import Bench

    clock = FakeClock(H)
    bench = Bench(rc(), clock=clock)
    clock.pause()                                      # paused elsewhere: physics, or a step button
    assert bench.paused
    bench.paused = False                               # what Space does: it resumes the clock itself
    assert not clock.paused
    bench.update(1 / 20)
    assert clock.n == 3
