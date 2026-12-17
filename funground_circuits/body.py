"""A body standing on a servo, worked out from its pieces: how heavy it is, where its centre is, and how hard it is
to get turning (CIR-30).

A servo's load (``c.servo(..., mass_g=, arm_mm=, inertia_g_cm2=)``) is three numbers: the mass, how far its centre is
from the shaft, and its own inertia about that centre. A real body is made of pieces: a block of plastic, a sensor
board stuck on it. ``Body`` adds them up::

    body = Body(Block(48.9, centre_mm=95.3, size_mm=(30, 220)), Point(2, at_mm=95.3))
    ankle = c.servo("5V", "GND", "D9", **body.servo_load())

Everything is measured along the body, from the servo's shaft, in the plane it turns in. A block's ``size_mm`` is
(across, along): its width across the body and its height along it, in that plane (its depth, along the shaft,
does not matter to its turning).

How hard a body is to turn about the shaft (its moment of inertia) has two parts: its mass at its centre's distance,
``m·d²``, and its own about its centre. A thin point has none of its own; a block has ``m·(a² + b²)/12``, from its
two sides in the plane it turns in. A tall block is harder to turn than a point of the same mass at its centre:
physics' body (220 mm tall, its centre 95 mm up) is about 40 % harder (6630 g·cm² about the shaft, not 4620).
"""
from dataclasses import dataclass


@dataclass
class Block:
    """A solid block of ``mass_g`` grams, its centre ``centre_mm`` from the shaft, ``size_mm`` (across, along)."""
    mass_g: float
    centre_mm: float
    size_mm: tuple = (0.0, 0.0)

    @property
    def own_g_cm2(self):
        a, b = self.size_mm
        return self.mass_g * (a * a + b * b) / 12 / 100          # g·mm² to g·cm²


@dataclass
class Point:
    """A small part, ``mass_g`` grams, ``at_mm`` from the shaft: too small to have inertia of its own."""
    mass_g: float
    at_mm: float

    @property
    def centre_mm(self):
        return self.at_mm

    @property
    def own_g_cm2(self):
        return 0.0


class Body:
    """Pieces (``Block`` and ``Point``) fixed together and carried on a servo's arm."""

    def __init__(self, *pieces):
        if not pieces:
            raise ValueError("a body needs at least one piece")
        self.pieces = pieces

    @property
    def mass_g(self):
        return sum(p.mass_g for p in self.pieces)

    @property
    def centre_mm(self):
        """Where its centre of mass is, from the shaft."""
        return sum(p.mass_g * p.centre_mm for p in self.pieces) / self.mass_g

    @property
    def inertia_g_cm2(self):
        """Its own inertia about its centre of mass, g·cm²: each piece's own, and each piece's mass at its distance
        from the body's centre (the parallel-axis rule)."""
        c = self.centre_mm
        return sum(p.own_g_cm2 + p.mass_g * (p.centre_mm - c) ** 2 / 100 for p in self.pieces)

    @property
    def about_shaft_g_cm2(self):
        """Its inertia about the servo's shaft, g·cm²: its own, and its mass at its centre's distance."""
        return self.inertia_g_cm2 + self.mass_g * self.centre_mm ** 2 / 100

    def servo_load(self):
        """The servo's three numbers for it: ``c.servo(..., **body.servo_load())``."""
        return {"mass_g": self.mass_g, "arm_mm": self.centre_mm, "inertia_g_cm2": self.inertia_g_cm2}


# Physics' one-servo stand-in, as solids built it (funground #60, d7f24bf; physics #38, 25c2650): the body block on
# the ankle's servo, and the MPU-6050 lean sensor on the body. Where on the body the sensor sits is not given: it is
# taken as at the block's centre (assumed). The foot side (runners, deck, tower, bracket and the SG90 itself) is the
# world's, not the servo's load: it is not here.
BODY_BLOCK = Block(48.9, centre_mm=95.3, size_mm=(30, 220))
SENSOR = Point(2.0, at_mm=95.3)
STAND_IN = Body(BODY_BLOCK, SENSOR)
ROCKER_MM = 100.0               # the foot's rocker radius; the ankle at its centre, 100 mm above its lowest point
FOOT_G = 34.6                   # the foot side, which the circuit does not carry
