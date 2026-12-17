"""The backend boundary: anything that can solve a ``Circuit`` document answers these two questions.

    operating_point(circuit) -> {net: volts}
    transient(circuit, stop, step, nets) -> (times, {net: [volts, ...]})

The circuit document (``Circuit.to_dict()``, schema ``funground-circuits/1``) is the only thing a backend is given;
no backend type leaks into parts, the board or the bench. Two backends exist:

- ``native``: this package's own solver. Pure Python; runs everywhere, including Play. The one the board uses.
- ``ngspice``: the ngspice program, desktop only, used by the tests as the reference (``funground_circuits.ngspice``).

A third (a WebAssembly SPICE, or Repath) would be one more class here; see the design note, section "Backends".
"""
from __future__ import annotations

import copy


class NativeBackend:
    name = "native"

    @staticmethod
    def available():
        return True

    def operating_point(self, circuit):
        r = circuit.solve()
        if not r.ok:
            raise ValueError("; ".join(str(p) for p in r.problems))
        return {n: r.v(n) for n in circuit.nets}

    def transient(self, circuit, stop, step, nets):
        """From the circuit as it stands (capacitors at their present voltage), on a copy: the circuit is not moved."""
        work = copy.deepcopy(circuit)
        times, traces = [0.0], {n: [] for n in nets}
        first = work.run(step * 1e-6, step * 1e-6) if any(hasattr(p, "accept") or p.kind in ("inductor", "dc_motor", "relay") for p in work.parts) else work.solve()
        for n in nets:
            traces[n].append(first.v(n))
        for k in range(1, int(round(stop / step)) + 1):
            r = work.run(step, step)
            if not r.ok:
                raise ValueError("; ".join(str(p) for p in r.problems))
            times.append(k * step)
            for n in nets:
                traces[n].append(r.v(n))
        return times, traces


class NgspiceBackend:
    name = "ngspice"

    @staticmethod
    def available():
        from . import ngspice
        return ngspice.available()

    def operating_point(self, circuit):
        from . import ngspice
        return ngspice.operating_point(circuit)

    def transient(self, circuit, stop, step, nets):
        from . import ngspice
        return ngspice.transient(circuit, stop, step, nets)


BACKENDS = {"native": NativeBackend, "ngspice": NgspiceBackend}


def backend(name="native"):
    """A backend by name. Raises ValueError if it is unknown or cannot run here."""
    if name not in BACKENDS:
        raise ValueError("no backend %r (there are: %s)" % (name, ", ".join(BACKENDS)))
    b = BACKENDS[name]
    if not b.available():
        raise ValueError("the %s backend cannot run here" % name)
    return b()
