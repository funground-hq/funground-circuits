"""CIR-16: sensors as their datasheets describe them (range, noise, response), starting with the LDR, and the
arithmetic every sensor shares (funground_circuits.sensing)."""
from __future__ import annotations

import math

import pytest

import funground_circuits as circuits
from funground_circuits import Circuit
from funground_circuits import parts as P
from funground_circuits.sensing import Figure, Lag, Noise, saturate


# --- the shared arithmetic ---------------------------------------------------------------------------------------------

def test_a_figure_is_datasheet_or_typical():
    f = Figure(20e-3, "s", "datasheet", "GL5528: rise time")
    assert "datasheet" in str(f) and "0.02 s" in str(f)
    with pytest.raises(ValueError):
        Figure(1, "s", "guess", "nowhere")


def test_saturate_stops_at_the_edges():
    assert saturate(-5, 0, 10) == 0 and saturate(15, 0, 10) == 10 and saturate(4, 0, 10) == 4


def test_a_lag_comes_63_percent_of_the_way_in_one_time_constant_and_settles():
    lag = Lag(rise=0.02, fall=0.03)
    assert lag.follow(0.0, 0.0) == 0.0                         # the first look: settled
    assert lag.follow(1.0, 0.02) == pytest.approx(1 - math.exp(-1))
    assert lag.follow(1.0, 0.5) == 1.0                         # within a millionth: there
    assert lag.follow(0.0, 0.53) == pytest.approx(math.exp(-1))  # falling: its own 30 ms
    assert lag.follow(5.0, 0.1) == 5.0                         # time went back (a new run): settled afresh
    with pytest.raises(ValueError):
        Lag(0)


def test_noise_is_one_draw_a_moment_and_repeats_from_its_seed():
    a, b = Noise(3), Noise(3)
    first = a.at(0.0, 2.0)
    assert a.at(0.0, 2.0) == first and b.at(0.0, 2.0) == first
    assert a.at(0.01, 2.0) != first
    draws = [Noise(7).at(t / 100, 1.0) for t in range(1)] + [a.at(t / 100, 1.0) for t in range(2, 2000)]
    mean = sum(draws) / len(draws)
    rms = math.sqrt(sum((d - mean) ** 2 for d in draws) / len(draws))
    assert abs(mean) < 0.1 and rms == pytest.approx(1.0, rel=0.1)


# --- the LDR -----------------------------------------------------------------------------------------------------------

def divider(lux=10.0, **kw):
    c = Circuit()
    nano = circuits.Nano(c)
    ldr = c.light_sensor("5V", "A0", lux=lux, name="LDR1", **kw)
    c.resistor("A0", "GND", 10000)
    return c, nano, ldr


def test_by_default_it_answers_at_once_and_exactly():
    c, nano, ldr = divider()
    assert nano.analog_read("A0") == 511
    ldr.lux = 1000
    assert nano.analog_read("A0") == divider(1000)[1].analog_read("A0")     # no time passed, already there
    assert ldr.state() is None and "respond" not in ldr.params()          # a document reads as before


def test_its_range_saturates_at_its_datasheet_ends():
    ldr = P.LightSensor("L")
    assert ldr.steady_ohms(0) == ldr.FIGURES["dark_ohms"].value == 1e6     # dark: at least 1 MΩ
    assert ldr.steady_ohms(1e-6) == 1e6
    assert ldr.steady_ohms(1e5) == ldr.steady_ohms(1e6) == 100.0            # bright: it stops at 100 Ω
    bright = 10 * (10000 / 100) ** (1 / 0.7)
    assert bright == pytest.approx(7197, rel=0.01)                         # where it stops: about 7,000 lux
    assert ldr.steady_ohms(bright * 0.9) > 100.0


@pytest.mark.parametrize("brighter", [True, False])
def test_responding_it_follows_a_change_in_its_datasheet_time(brighter):
    start, end = (10.0, 1000.0) if brighter else (1000.0, 10.0)
    c, nano, ldr = divider(start, respond=True)
    nano.analog_read("A0")
    ldr.lux = end
    tau = 0.020 if brighter else 0.030
    nano.advance(tau)
    a, b = math.log(ldr.steady_ohms(start)), math.log(ldr.steady_ohms(end))
    assert math.log(ldr.ohms) == pytest.approx(b + (a - b) * math.exp(-1), rel=1e-6)
    nano.advance(10 * tau)
    assert ldr.ohms == pytest.approx(ldr.steady_ohms(end), rel=1e-4)


def test_responding_the_board_reads_the_light_coming_up():
    c, nano, ldr = divider(10.0, respond=True)
    nano.analog_read("A0")
    ldr.lux = 1000
    seen = []
    for _ in range(6):
        nano.advance(0.01)
        seen.append(nano.analog_read("A0"))
    assert seen == sorted(seen) and seen[0] < seen[-1] - 100            # rising over tens of milliseconds
    assert seen[-1] >= divider(1000)[1].analog_read("A0") - 20


def test_noisy_it_wanders_by_its_stated_figure_and_repeats_from_its_seed():
    c, nano, ldr = divider(300.0, noise=True, seed=5)
    reads = []
    for _ in range(400):
        nano.advance(0.01)
        reads.append(ldr.ohms)
    steady = ldr.steady_ohms(300.0)
    logs = [math.log(r / steady) for r in reads]
    rms = math.sqrt(sum(x * x for x in logs) / len(logs))
    assert rms == pytest.approx(0.7 * 0.01, rel=0.2)                    # 1 % of light: 0.7 % of resistance
    again = divider(300.0, noise=True, seed=5)
    again[1].advance(0.01)
    assert again[2].ohms == reads[0]


def test_its_figures_are_labelled_and_said():
    ldr = P.LightSensor("L")
    assert {f.label for f in ldr.FIGURES.values()} <= {"datasheet", "typical"}
    assert ldr.FIGURES["rise"].label == "datasheet" and ldr.FIGURES["noise"].label == "typical"
    assert "20 ms rise" in ldr.assumptions and "30 ms decay" in ldr.assumptions


def test_a_responding_ldr_goes_into_a_document_and_comes_back():
    c, nano, ldr = divider(50.0, respond=True, noise=True, seed=9)
    back = Circuit.from_dict(c.to_dict())["LDR1"]
    assert (back.respond, back.noise, back.seed, back.lux) == (True, True, 9, 50.0)
