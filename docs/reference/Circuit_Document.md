# The circuit document (schema `funground-circuits/1`)

A circuit saved as plain data: `Circuit.to_dict()` writes it, `Circuit.from_dict(data)` reads it, and
`json.dumps` / `json.loads` turn it into text. It says *what is joined to what* and *what each part is*; it says
nothing about where anything is drawn, so any view (cards, a schematic, a breadboard) can show the same document.

## An example

A knob on A0 of a Nano, as saved:

```json
{
  "schema": "funground-circuits/1",
  "name": "a knob on A0",
  "parts": [
    {
      "kind": "potentiometer",
      "name": "POT1",
      "nodes": {"a": "5V", "wiper": "A0", "b": "GND"},
      "params": {"ohms": 10000, "turn": 0.25}
    }
  ],
  "board": {
    "type": "nano",
    "onboard_led": true,
    "pins": {
      "D13": {"mode": "input", "level": 0},
      "A0": {"mode": "input", "level": 0}
    }
  }
}
```

## The fields

| Field | Type | Meaning |
|---|---|---|
| `schema` | string | always `"funground-circuits/1"` for this version; a reader refuses any other |
| `name` | string | the circuit's title |
| `parts` | list | the parts, in the order they were added (the order names are given out in) |
| `parts[].kind` | string | one of the kinds below |
| `parts[].name` | string | unique in the circuit |
| `parts[].nodes` | object | terminal name → net name; every terminal of the kind must be there |
| `parts[].params` | object | the part's values, in SI units |
| `board` | object, optional | the simulated board wired in; its own parts (supplies, the L light) are not listed in `parts` |
| `board.type` | string | `"nano"` or `"uno"`; a reader refuses any other and names the known ones |
| `board.onboard_led` | bool | whether the L light on D13 is there |
| `board.pins` | object | pin net → `{"mode": "input" \| "input_pullup" \| "output", "level": 0 \| 1}` |

## The kinds

| `kind` | Terminals | `params` (units) |
|---|---|---|
| `resistor` | `a`, `b` | `ohms` |
| `switch` | `a`, `b` | `closed` (bool), `momentary` (bool); `bounce_ms` and `seed` only when it bounces (FC-S-063) |
| `potentiometer` | `a`, `wiper`, `b` | `ohms`, `turn` (0 to 1; 0 is at `b`) |
| `lcd_i2c` | `vcc`, `gnd`, `sda`, `scl` | `address`, `contrast` |
| `dht11` | `vcc`, `data`, `gnd` | `celsius`, `humidity`, `module`, `powered_at` |
| `slot_sensor` | `vcc`, `gnd`, `out` | `slots`, `turns_per_second`, `phase`, `pullup_ohms`, `on_ohms`, `supply_ohms` |
| `line_sensor` | `vcc`, `gnd`, `do`, `ao` | `reflectance`, `trip` |
| `l293d` | `vcc1`, `vcc2`, `gnd`, `en12`, `en34`, `a1` … `a4`, `y1` … `y4` | `high_ohms`, `low_ohms`, `logic_ohms` |
| `uln2003` | `gnd`, `com`, `in1` … `in7`, `out1` … `out7` | `input_ohms`, `on_ohms` |
| `28byj48` | `common`, `a`, `b`, `c`, `d` | `coil_ohms` |
| `74hc595` | `vcc`, `gnd`, `ser`, `srclk`, `rclk`, `oe`, `srclr`, `q0` … `q7`, `q7s` | `output_ohms` |
| `gates` | `vcc`, `gnd`, `1a`, `1b`, `2a`, `2b`, `3a`, `3b`, `4a`, `4b`, `1y` … `4y` | `chip` (`74hc00`, `74hc08`, `74hc32` or `74hc86`), `output_ohms` |
| `74hc14` | `vcc`, `gnd`, `1a` … `6a`, `1y` … `6y` | `output_ohms` |
| `74hc74` | `vcc`, `gnd`, `1d`, `1cp`, `1sd`, `1rd`, `2d`, `2cp`, `2sd`, `2rd`, `1q`, `1qn`, `2q`, `2qn` | `output_ohms` |
| `74hc393` | `vcc`, `gnd`, `1cp`, `1mr`, `2cp`, `2mr`, `1q0` … `1q3`, `2q0` … `2q3` | `output_ohms` |
| `74hc4511` | `vcc`, `gnd`, `d0` … `d3`, `le`, `bl`, `lt`, `a` … `g` | `output_ohms` |
| `lcd1602` | `vss`, `vdd`, `vo`, `rs`, `rw`, `e`, `d0`–`d7` | none (its controller's state is not saved) |
| `light_sensor` | `a`, `b` | `lux`, `ohms_at_10_lux`, `gamma`, `dark_ohms` |
| `battery` | `plus`, `minus` | `volts`, `ohms` (internal), `mah` (capacity; only when given) |
| `mpu6050` | `vcc`, `gnd`, `sda`, `scl` | `pitch`, `roll`, `turn_x`, `turn_y`, `turn_z`, `celsius`, `ad0` |
| `ssd1306` | `vcc`, `gnd`, `sda`, `scl` | `sa0` |
| `ds3231` | `vcc`, `gnd`, `sda`, `scl` | `time` (the date and time held at `set_at`), `weekday`, `set_at`, `celsius` |
| `rotary_encoder` | `vcc`, `gnd`, `clk`, `dt`, `sw` | `steps` (where the knob is, 4 a click), `pressed` (bool), `target` (where a turn in progress is going; left out when still) |
| `ds18b20` | `vdd`, `dq`, `gnd` | `celsius`, `bits` (9 to 12), `converted` (the last temperature it worked out), `module` (bool), `serial` (its address's 48 bits; left out: made from its name) |
| `touch_plate` | `plate`, `gnd` | `touched` (bool), `plate_farads`, `body_farads`, `start_volts` |
| `battery` | `plus`, `minus` | `volts`, `ohms` (internal) |
| `diode` | `anode`, `cathode` | `saturation` (A), `emission` |
| `1n4007` | `anode`, `cathode` | as `diode` |
| `led` | `anode`, `cathode` | `color`, `forward_volts` (at 10 mA) |
| `segment` | `anode`, `cathode` | as `led`, and `display`, `digit` (1 to 4, or 1 for a one-digit display), `segment` (a to g, dp), `common` (`cathode` or `anode`). A display's 32 come back as parts; `FourDigitDisplay.find(circuit, name)` gives back the object that reads them |
| `pixel_ring` | `vdd`, `din`, `gnd` | `count`, `colors` (each pixel's latched colour as `RRGGBB`, space-separated) |
| `rc522` | `vcc`, `gnd`, `sda`, `sck`, `mosi`, `miso`, `rst` | `uids` (each card's UID in hex, space-separated), `present` (which card is on it; -1 none) |
| `capacitor` | `a`, `b` | `farads`, `start_volts` |
| `inductor` | `a`, `b` | `henries`, `start_amps` |
| `relay` | `coil_a`, `coil_b`, `com`, `no`, `nc` | `ohms`, `henries`, `pull_in`, `drop_out`, `contact_ohms` |
| `pir` | `vcc`, `out`, `gnd` | `motion` |
| `sound_sensor` | `vcc`, `out`, `gnd` | `loud`, `low_when_loud` |
| `soil_probe` | `a`, `b` | `moisture`, `dry_ohms`, `wet_ohms` |
| `dc_motor` | `plus`, `minus` | `ohms`, `henries`, `k`, `inertia`, `friction`, `load_torque`, `stalled` |
| `npn` | `collector`, `base`, `emitter` | `saturation` (A), `beta`, `beta_reverse`, `early_volts` (V) |
| `2n2222` | `collector`, `base`, `emitter` | as `npn` |
| `tip120` | `collector`, `base`, `emitter` | `beta` (each of its two transistors), `saturation` (A, the first's) |
| `nmos` | `drain`, `gate`, `source` | `threshold` (V), `gain` (A/V²) |
| `regulator` | `in`, `gnd`, `out` | `volts`, `dropout` (V), `quiescent` (A) |
| `piezo` | `a`, `b` | `farads`, `start_volts` |
| `servo` | `plus`, `gnd`, `signal` | `load` (`idle`, `moving` or `stalled`), `angle` (where its arm is, degrees) |
| `tmp36` | `vs`, `out`, `gnd` | `celsius` |
| `hcsr04` | `vcc`, `trig`, `echo`, `gnd` | `distance_cm` (null: nothing in range) |
| `i2c_lcd` | `vcc`, `gnd`, `sda`, `scl` | `address` (8 to 119, usually 39 = 0x27), `pullups` |
| `vs1838b` | `out`, `gnd`, `vcc` | none (a remote's presses are not saved) |

## Rules

- **Nets are names.** Terminals with the same net name are joined. `GND` and `0` both mean the reference.
- **Stable IDs.** A part's `name` is its ID; renaming is removing and adding.
- **No layout here.** A view that needs positions keeps them in its own data, keyed by part name, so the electrical
  document never changes because something was moved on screen.
- **Versioned.** A change that an old reader would misread makes `funground-circuits/2`; adding an optional field
  with a default does not.
- **Round trip.** `from_dict(to_dict(c))` solves to the same answer (tested to Newton's 1 µV tolerance).
