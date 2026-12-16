"""The learner ladder's night light (FC-S-018, FC-S-019): each rung's path, run end to end, and the numbers its lesson
page quotes. Every number is simulated; these tests keep the pages true to the solver."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LADDER = REPO / "examples" / "ladder"
PAGES = REPO / "docs" / "learn" / "ladder"
sys.path.insert(0, str(LADDER))

from funground_circuits import engines       # noqa: E402

import night_light as NL                     # noqa: E402
import night_light_predict as predict        # noqa: E402
import night_light_spark as spark            # noqa: E402


# The pages quote the default engine, Repath. The native reference agrees to about 3 figures, not to the last digit
# a page prints, so page-quoting checks run on Repath alone; the paths themselves run on both.
quoted_on_repath = pytest.mark.skipif(engines.chosen() != "repath",
                                      reason="the pages quote the default engine, Repath, digit for digit")


# --- the night light itself ---------------------------------------------------------------------------------------

def test_lesson_4_s_night_light_lights_in_the_dark_and_not_at_a_desk():
    dark, desk = NL.at(lux=2), NL.at(lux=300)
    assert dark["on"] and dark["a0_reading"] == 250
    assert dark["led_milliamps"] == pytest.approx(11.8, abs=0.05)      # both engines
    assert not desk["on"] and desk["led_milliamps"] == pytest.approx(0, abs=0.01)
    assert NL.switch_on_lux() == pytest.approx(10.0, abs=0.01)


# --- 30 minutes: one value changed, and what it did ----------------------------------------------------------------

def page_says(page, text):
    assert text in (PAGES / page).read_text(encoding="utf-8"), f"{page} no longer says {text!r}"


@quoted_on_repath
def test_the_spark_as_shipped_shows_the_led_resistor_change_the_page_quotes():
    out = "\n".join(spark.report())
    assert "LED current                  11.8 mA        2.9 mA" in out
    assert "You changed led_ohms: 220 Ω → 1,000 Ω." in out
    assert "dimmer" in out
    for line in out.splitlines()[:7] + ["You changed led_ohms: 220 Ω → 1,000 Ω."]:
        page_says("30_minutes.md", line)


@pytest.mark.parametrize("change, says", [
    ({"dark": 300}, "It now comes on below 2.8 lux, not below 10.0 lux."),
    ({"fixed_ohms": 4_700}, "It now comes on below 29.4 lux, not below 10.0 lux."),
    ({"color": "blue"}, "A blue LED drops 2.99 V, a yellow one 2.11 V"),
    ({"led_ohms": 100}, "mA, more than the 20 mA it is rated for (a typical 5 mm LED)"),
])
def test_each_single_change_the_page_lists_does_what_it_says(change, says):
    out = "\n".join(spark.report({**NL.ORIGINAL, **change}))
    assert says in out
    assert "Change one at a time" not in out


@quoted_on_repath
def test_the_page_s_table_matches_the_solver():
    rows = {"2.8 lux": {"dark": 300}, "29.4 lux": {"fixed_ohms": 4_700}}
    for text, change in rows.items():
        assert f"{NL.switch_on_lux(change):.1f} lux" == text
        page_says("30_minutes.md", text)
    assert NL.at({"fixed_ohms": 4_700})["a0_reading"] == 135
    assert f"{NL.at({'color': 'blue'})['led_milliamps']:.1f} mA" == "8.2 mA"
    assert f"{NL.at({'led_ohms': 100})['led_milliamps']:.1f} mA" == "22.8 mA"
    for text in ("A0 reads 135", "8.2 mA, not 11.8 mA", "22.8 mA, and two warnings"):
        page_says("30_minutes.md", text)


def test_two_changes_at_once_are_named_and_the_learner_told_to_change_one():
    out = "\n".join(spark.report({**NL.ORIGINAL, "led_ohms": 1000, "dark": 700}))
    assert "You changed 2 values: led_ohms, dark. Change one at a time" in out


def test_nothing_changed_says_so():
    assert "Nothing changed yet" in "\n".join(spark.report(dict(NL.ORIGINAL)))


# --- 3 hours: predict, run, explain -------------------------------------------------------------------------------

def test_every_difference_is_explained_in_the_model_s_own_words():
    result = NL.at(lux=2)["result"]
    lines = result.assumptions()
    for name, _formula, textbook, simulated, _unit, reasons in predict.rows():
        assert reasons, name
        for kind, clause in reasons:
            assert any(line.startswith(kind + " (") and clause in line for line in lines), (name, clause)


def test_the_differences_are_the_size_the_reasons_say():
    rows = {r[0]: r for r in predict.rows()}
    # The input's 1e8 ohm leak, in parallel with R1's 10 kilohms, pulls A0 down by about a ten-thousandth.
    _, _, text, sim, _, _ = rows["A0 volts at 2 lux"]
    leak = 1e8 * 10_000 / (1e8 + 10_000)
    assert sim == pytest.approx(5 * leak / (predict.ldr_ohms(2) + leak), rel=1e-4)
    assert -1e-4 < sim - text < 0
    # Rounded down: the reading is the whole number below volts x 1024 / 5.
    _, _, text, sim, _, _ = rows["A0 reads at 2 lux"]
    assert sim == int(rows["A0 volts at 2 lux"][3] * 1024 / 5) and 0 < text - sim < 1
    # The LED's own drop at this current, and the pin's 25 ohms, not 2 V and 0 ohms.
    _, _, text, sim, _, _ = rows["LED current, LED on"]
    led_volts = NL.at(lux=2)["led_volts"]
    assert sim == pytest.approx((5 - led_volts) / (220 + 25) * 1000, rel=2e-3)
    assert text - sim > 1.5
    # The leak again: a slightly lower A0 needs slightly more light.
    _, _, text, sim, _, _ = rows["comes on below (lux)"]
    assert 0 < sim - text < 0.01


def test_a_reason_that_is_not_in_the_model_is_refused():
    with pytest.raises(ValueError, match="is not in the pin model"):
        predict.why([("pin", "made-up words")], NL.at(lux=2)["result"])


@quoted_on_repath
def test_the_report_compares_the_learner_s_own_predictions():
    mine = {**predict.MINE, "A0 volts at 2 lux": 1.2}
    out = "\n".join(predict.report(mine))
    assert "yours          1.2 V" in out and "+0.0238 V from yours" in out
    assert "(not yet predicted)" in out
    assert out.startswith("Every 'simulated' number is solved by the circuit's models")


@quoted_on_repath
def test_the_3_hour_page_quotes_the_numbers_the_script_prints():
    out = "\n".join(predict.report())
    for quoted in re.findall(r"^(  (?:textbook|simulated|difference|why).*)$",
                             (PAGES / "3_hours.md").read_text(encoding="utf-8"), re.M):
        assert quoted in out, quoted
