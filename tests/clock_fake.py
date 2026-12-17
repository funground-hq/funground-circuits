"""A stand-in for funground core's simulation clock, for circuits' tests only (FC-S-017).

It follows ADR-P2 §§ 2 and 3 to the letter and does nothing else: no events, controllers or links. The real clock is
core's: ``funground.core_contracts.clock.Clock`` (ADR-P2 § 8, C1; funground #40, not merged). When it lands, these
tests run against it instead and this file goes.
"""
from __future__ import annotations

CAP_STEPS = 8
TOLERANCE = 1e-9


class FakeClock:
    def __init__(self, step=1 / 60, scale=1.0):
        self.h, self.scale = step, scale
        self.n, self.acc, self.alpha = 0, 0.0, 0.0
        self.paused = False
        self.dropped_seconds = 0.0
        self.domains = []

    @property
    def t(self):
        return self.n * self.h                         # never summed: two runs agree to the bit

    def add(self, domain):
        self.domains.append(domain)

    def _one(self):
        self.n += 1
        for d in self.domains:
            d.advance_to(self.t)

    def tick(self, frame_dt):
        if self.paused:
            self.acc, self.alpha = 0.0, 1.0
            return 0, self.alpha
        want = self.acc + frame_dt * self.scale
        cap = CAP_STEPS * self.h
        if want > cap:
            self.dropped_seconds += want - cap
        self.acc = min(want, cap)
        steps = 0
        while self.acc >= self.h - TOLERANCE:
            self._one()
            self.acc -= self.h
            steps += 1
        self.acc = max(self.acc, 0.0)
        self.alpha = min(max(self.acc / self.h, 0.0), 1.0)
        return steps, self.alpha

    def pause(self):
        self.paused, self.acc, self.alpha = True, 0.0, 1.0

    def resume(self):
        self.paused = False

    def step(self):
        self._one()
        self.alpha = 1.0

    def run(self, seconds):
        for _ in range(round(seconds / self.h)):
            self._one()
