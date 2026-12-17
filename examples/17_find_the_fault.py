"""Find the fault (CIR-10, lesson 16): three broken circuits. Measure each one, then say which part is at fault, which
kind of fault, and why, quoting what you measured.

Run it: python examples/17_find_the_fault.py. It prints; no window. The first case is answered for you; fill in
ANSWERS for the other two and run it again. Your answers are saved to find_the_fault.json for your teacher.
"""
import funground_circuits as circuits
from funground_circuits import faults

# (part, fault, why). The fault is one of: "backwards", "open", "wrong value", "short".
ANSWERS = {
    "dark LED": ("LED1", "backwards", "LED1 has -9 V across it and 0 A through it"),
    "broken wire": None,
    "dim LED": None,
}

log = faults.Log("me")
for name, answer in ANSWERS.items():
    case = faults.case(name, log)
    print("==", name, "==")
    print(case.story)
    print(case.probe.table())                   # the meters: volts across and amps through every part
    if answer is None:
        print("Your turn: measure more with case.probe.volts(a, b) and case.probe.amps(part).", case.hint())
    else:
        print(case.answer(*answer))
    print()

print(log)
log.save("find_the_fault.json")
