"""FC-S-059 (NEO): a ring of WS2812B colour pixels, driven a whole frame at a time. Colour order, frame timing, the
library's brightness, the current the ring draws from the supply, and the checks show() makes before it latches."""
from __future__ import annotations

import pytest

import funground_circuits as circuits
from funground_circuits import parts as P
from funground_circuits.board import NeoPixel


def wired(count=16, vdd="5V", ohms=330):
    c = circuits.Circuit("ring")
    uno = circuits.Uno(c)
    if ohms:
        c.resistor("D6", "din", ohms)
    ring = c.pixel_ring(vdd, "din" if ohms else "D6", count=count)
    return c, uno, ring


def test_a_frame_is_green_red_blue_and_takes_its_bits_and_the_latch():
    c, uno, ring = wired()
    strip = uno.neopixel(6, 16)
    strip.set_pixel_color(0, 255, 0, 0)                  # red
    strip.set_pixel_color(1, 0, 0, 255)                  # blue
    before = c.time
    assert strip.show()
    assert strip.frame[:6] == bytes([0, 255, 0, 0, 0, 255])                  # G R B, G R B
    assert len(strip.frame) == 16 * 3
    assert strip.last_show_seconds == pytest.approx(16 * 24 * 1.25e-6 + 50e-6)  # 530 µs
    assert c.time - before == pytest.approx(strip.last_show_seconds)
    assert ring.pixels[:3] == [(255, 0, 0), (0, 0, 255), (0, 0, 0)]


def test_brightness_scales_colours_as_they_are_set_as_the_library_does():
    c, uno, ring = wired()
    strip = uno.neopixel(6, 16)
    strip.set_pixel_color(0, 255, 255, 255)
    strip.set_brightness(64)
    strip.set_pixel_color(1, 255, 128, 3)
    assert strip.buffer[0] == (255, 255, 255)            # set before: not scaled
    assert strip.buffer[1] == (64, 32, 0)                # (c x 65) >> 8
    strip.set_brightness(255)
    strip.set_pixel_color(2, 255, 128, 3)
    assert strip.buffer[2] == (255, 128, 3)


def test_the_ring_draws_twenty_milliamps_a_colour_at_full_from_its_supply():
    c, uno, ring = wired()
    strip = uno.neopixel(6, 16)
    strip.fill(strip.color(255, 0, 0))
    strip.show()
    assert strip.current() == pytest.approx(16 * 0.020, rel=0.01)           # 320 mA of red
    assert [q for q in uno.result.problems if q.part == "5V supply"] == []


def test_full_white_on_sixteen_pixels_is_more_than_a_usb_port_gives():
    c, uno, ring = wired()
    strip = uno.neopixel(6, 16)
    strip.fill(strip.color(255, 255, 255))
    strip.show()
    assert strip.current() == pytest.approx(16 * 0.060, rel=0.02)           # nearly 1 A
    over = [q for q in uno.result.problems if q.part == "5V supply"]
    assert over and over[0].kind == "over_rating" and "500 mA" in over[0].message
    strip.set_brightness(64)
    strip.fill(strip.color(255, 255, 255))
    strip.show()
    assert strip.current() == pytest.approx(16 * 0.060 * 64 / 255, rel=0.02)   # about 240 mA: within it
    assert [q for q in uno.result.problems if q.part == "5V supply"] == []


def test_a_short_frame_leaves_the_far_pixels_as_they_were_and_a_long_one_is_cut():
    c, uno, ring = wired()
    full = uno.neopixel(6, 16)
    full.fill(full.color(0, 0, 255))
    full.show()
    short = uno.neopixel(6, 8)
    short.fill(short.color(255, 0, 0))
    short.show()
    assert ring.pixels[7] == (255, 0, 0) and ring.pixels[8] == (0, 0, 255)
    long = uno.neopixel(6, 24)
    long.fill(long.color(0, 255, 0))
    assert long.show() and ring.pixels == [(0, 255, 0)] * 16
    assert long.last_show_seconds == pytest.approx(24 * 30e-6 + 50e-6)


def test_the_data_line_may_go_straight_to_din():
    c, uno, ring = wired(ohms=0)
    strip = uno.neopixel(6, 16)
    strip.fill(strip.color(1, 2, 3))
    assert strip.show() and ring.pixels[0] == (1, 2, 3)


def test_no_ring_on_the_pin_is_said_and_nothing_is_latched():
    c, uno, ring = wired()
    strip = uno.neopixel(7, 16)
    strip.fill(strip.color(255, 0, 0))
    assert not strip.show()
    assert "no pixel ring has its DIN on D7" in strip.problem
    assert ring.pixels[0] == (0, 0, 0)


def test_a_ring_on_three_point_three_volts_takes_no_colours():
    c, uno, ring = wired(vdd="3V3")
    strip = uno.neopixel(6, 16)
    strip.fill(strip.color(255, 0, 0))
    assert not strip.show()
    assert "under the 3.5 V its pixels need" in strip.problem


def test_a_data_line_pulled_down_too_far_cannot_be_read():
    c, uno, ring = wired(ohms=10_000)
    c.resistor("din", "GND", 10_000)                      # a divider: a HIGH reaches DIN at 2.5 V, under 0.7 x 5 V
    strip = uno.neopixel(6, 16)
    strip.fill(strip.color(255, 0, 0))
    assert not strip.show()
    assert "the pixels cannot read the data" in strip.problem and ring.pixels[0] == (0, 0, 0)


def test_colours_pack_and_unpack_as_the_library_s():
    assert NeoPixel.color(255, 128, 1) == 0xFF8001
    assert NeoPixel.color_hsv(0) == 0xFF0000
    assert NeoPixel.color_hsv(65536 // 3) == 0x00FF00
    c, uno, ring = wired()
    strip = uno.neopixel(6, 4)
    strip.set_pixel_color(1, 0x123456)
    strip.set_pixel_color(9, 0xFFFFFF)                   # past the end: nothing, as the library
    assert strip.get_pixel_color(1) == 0x123456 and strip.get_pixel_color(9) == 0
    strip.clear()
    assert strip.buffer == [(0, 0, 0)] * 4 and strip.num_pixels() == 4


def test_the_ring_s_colours_come_back_from_a_document_and_it_explains_itself():
    c, uno, ring = wired()
    strip = uno.neopixel(6, 16)
    strip.fill(strip.color(0, 255, 0), 0, 4)
    strip.show()
    again = circuits.Circuit.from_dict(c.to_dict())
    assert again["RING1"].pixels == ring.pixels
    assert uno.result.explain("RING1").startswith("RING1, a ring of 16 colour pixels, has 4 lit and draws 79.9 mA")


def test_a_ring_needs_a_pixel():
    with pytest.raises(ValueError, match="at least one pixel"):
        P.PixelRing("R", count=0)


def test_the_bench_draws_the_ring_as_one_card(monkeypatch):
    monkeypatch.setenv("FUNGROUND_HEADLESS", "1")
    pytest.importorskip("funground")
    from funground_circuits.bench import _kind_label, _value_label
    c, uno, ring = wired()
    bench = circuits.Bench(uno)
    assert ring in bench.cards()
    assert (_kind_label(ring), _value_label(ring)) == ("WS2812B pixel ring", "16 pixels")
