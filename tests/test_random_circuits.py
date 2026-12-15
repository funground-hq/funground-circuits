"""Random circuits a learner could wire: the solver never crashes, and when it answers, the answer obeys
Kirchhoff's current law. A failure is reported as a Problem, never raised."""
from __future__ import annotations

import random

import pytest

import funground_circuits as circuits


def random_circuit(seed):
    rnd = random.Random(seed)
    c = circuits.Circuit("random %d" % seed)
    nets = ["GND", "a", "b", "c", "d"]
    c.battery(rnd.choice(nets[1:]), "GND", rnd.choice([1.5, 5, 9]), ohms=rnd.choice([0, 0.5]))
    for _ in range(rnd.randint(1, 7)):
        x, y = rnd.sample(nets, 2)
        kind = rnd.choice(["r", "r", "led", "diode", "switch", "cap", "pot", "ldr"])
        if kind == "r":
            c.resistor(x, y, rnd.choice([1, 100, 220, 10_000, 1e6]))
        elif kind == "led":
            c.led(x, y, color=rnd.choice(["red", "green", "blue"]))
        elif kind == "diode":
            c.diode(x, y)
        elif kind == "switch":
            c.switch(x, y, closed=rnd.random() < 0.5)
        elif kind == "cap":
            c.capacitor(x, y, rnd.choice([1e-6, 100e-6]))
        elif kind == "pot":
            c.potentiometer(x, rnd.choice(nets), y, turn=rnd.random())
        else:
            c.light_sensor(x, y, lux=rnd.choice([0, 1, 300, 1e5]))
    return c


def kcl_residue(result, circuit):
    total = {}
    for p in circuit.parts:
        r = p.report(result.solution)
        if len(p.nodes) != 2 or isinstance(p, circuits.Capacitor):
            continue
        sign = 1 if isinstance(p, circuits.VoltageSource) else -1
        a, b = p.nodes
        total[a] = total.get(a, 0) + sign * r["amps"]
        total[b] = total.get(b, 0) - sign * r["amps"]
    return max((abs(v) for n, v in total.items() if n != "GND"), default=0.0)


@pytest.mark.parametrize("seed", range(500))
def test_random_circuit_solves_or_says_why(seed):
    c = random_circuit(seed)
    r = c.solve()
    if not r.ok:
        assert r.problems and r.problems[0].kind in ("short", "no_ground", "singular", "no_convergence")
        return
    has_three_ended = any(isinstance(p, circuits.Potentiometer) for p in c.parts)
    if not has_three_ended:
        biggest = max(abs(c[p.name].report(r.solution)["amps"]) for p in c.parts) or 1.0
        assert kcl_residue(r, c) <= 1e-6 * max(1.0, biggest)
    r = c.run(0.05)
    assert r.ok or r.problems
