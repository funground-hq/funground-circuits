"""FC-S-028 (CIR-12), circuits over time: an RC filter smoothing PWM, and a scope with a time base on the shared clock.

(The capacitor's τ = R × C line is tests/test_time_constants.py.)
"""
from __future__ import annotations

import math

import pytest

import funground_circuits as circuits
from funground_circuits.domain import CircuitDomain
from funground_circuits.scope import Scope

from clock_fake import FakeClock

H = 1 / 60


# --- an RC filter: PWM in, a steady voltage out ---------------------------------------------------------------------

def rc_filter(value=128, ohms=10_000, farads=10e-6):
    c = circuits.Circuit("filter")
    nano = circuits.Nano(c, onboard_led=False)
    c.resistor("D9", "out", ohms)
    c.capacitor("out", "GND", farads)
    nano.analog_write(9, value)
    return c


def ripple_exact(volts, duty, period, tau):
    """Peak-to-peak ripple of a square wave through an RC low-pass, settled: charging for duty × period, emptying for
    the rest, each an exponential with time constant tau."""
    a, b = math.exp(-duty * period / tau), math.exp(-(1 - duty) * period / tau)
    return volts * (1 - a) * (1 - b) / (1 - a * b)


@pytest.mark.parametrize("value", [64, 128, 192])
def test_an_rc_filter_turns_pwm_into_its_average(value):
    c = rc_filter(value)
    tau = c.solve().time_constants()[0].seconds              # about 0.1 s
    c.run(10 * tau)                                          # settled
    volts = [c.run(1e-4).v("out") for _ in range(400)]       # 40 ms: about 20 PWM periods
    assert sum(volts) / len(volts) == pytest.approx(5.0 * value / 255 * 10_000 / 10_025, rel=0.01)


def test_the_ripple_is_what_the_time_constant_says():
    c = rc_filter(128)
    tau = c.solve().time_constants()[0].seconds
    c.run(10 * tau)
    volts = [c.run(2e-5).v("out") for _ in range(2000)]      # 40 ms at 20 µs: every PWM edge resolved
    expected = ripple_exact(5.0, 128 / 255, 1 / 490.196, tau)   # about 25 mV
    assert max(volts) - min(volts) == pytest.approx(expected, rel=0.15)


def test_a_bigger_capacitor_means_less_ripple_and_a_slower_start():
    small, big = rc_filter(128, farads=10e-6), rc_filter(128, farads=100e-6)
    assert big.solve().time_constants()[0].seconds == pytest.approx(10 * small.solve().time_constants()[0].seconds)
    for c in (small, big):
        c.run(10 * c.solve().time_constants()[0].seconds)  # settled, or the climb would count as ripple
    ripple = {}
    for name, c in (("small", small), ("big", big)):
        volts = [c.run(2e-5).v("out") for _ in range(500)]
        ripple[name] = max(volts) - min(volts)
    assert ripple["big"] < ripple["small"] / 5


# --- a scope with a time base --------------------------------------------------------------------------------------

def test_a_time_base_is_ten_divisions():
    scope = Scope(["a"], time_base=0.5)
    assert scope.seconds == 5.0 and scope.time_base == 0.5
    assert scope.label() == "500 ms/div"


def test_on_the_clock_a_division_is_whole_steps():
    scope = Scope(["a"], time_base=0.1, step=H)
    assert scope.steps_per_division == 6 and scope.time_base == 6 * H
    assert scope.label() == "100 ms/div · 6 steps"
    rounded = Scope(["a"], time_base=0.04, step=H)          # 2.4 steps: rounded to 2
    assert rounded.steps_per_division == 2 and rounded.time_base == 2 * H
    tiny = Scope(["a"], time_base=0.001, step=H)            # under a step: one step, never none
    assert tiny.steps_per_division == 1 and tiny.label() == "16.7 ms/div · 1 step"


def test_without_a_time_base_the_scope_is_as_before():
    scope = Scope(["a"], seconds=5.0)
    assert scope.time_base is None and scope.divisions() == [] and scope.label() == "last 5 s"


def test_a_time_base_must_be_positive():
    with pytest.raises(ValueError, match="more than 0 seconds a division"):
        Scope(["a"], time_base=0)


def stepped_scope(time_base, seconds_run):
    c = circuits.Circuit("rc")
    c.battery("p", "GND", 5.0)
    c.resistor("p", "a", 10_000)
    c.capacitor("a", "GND", 47e-6)
    clock = FakeClock(H)
    scope = Scope(["a"], time_base=time_base, step=H)
    clock.add(CircuitDomain(c, on_step=scope.sample))
    for _ in range(round(seconds_run * 60)):
        clock.tick(H)
    return scope


def test_every_grid_line_falls_on_a_step_s_sample_to_the_bit():
    scope = stepped_scope(0.1, 3.0)
    sample_times = {t for t, _ in scope.trace("a")}
    lines = scope.divisions()
    assert len(lines) in (10, 11)                           # ten divisions: ten or eleven lines, as they scroll
    assert all(t in sample_times for t in lines)
    assert all(b - a == pytest.approx(0.1, abs=1e-12) for a, b in zip(lines, lines[1:]))


def test_the_scope_keeps_a_whole_screen_at_one_sample_a_step():
    scope = stepped_scope(2.0, 30.0)                        # 20 s on screen: 1200 steps, more than the old 600
    trace = scope.trace("a")
    assert trace[-1][0] - trace[0][0] == pytest.approx(20.0, abs=2 * H)


def test_a_bench_with_a_clock_gives_its_scope_the_clock_s_steps():
    pytest.importorskip("funground")
    from funground_circuits.bench import Bench

    c = circuits.Circuit("rc")
    c.battery("p", "GND", 5.0)
    c.resistor("p", "a", 10_000)
    c.capacitor("a", "GND", 47e-6)
    bench = Bench(c, scope=["a"], scope_time_base=0.25, clock=FakeClock(H))
    assert bench.scope.steps_per_division == 15 and bench.scope.seconds == pytest.approx(2.5)
    plain = Bench(c, scope=["a"], scope_time_base=0.25)
    assert plain.scope.steps_per_division is None and plain.scope.seconds == 2.5
