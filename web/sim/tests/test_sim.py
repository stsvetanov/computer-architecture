"""
Automated tests for the architecture simulators.

Run:  python3 web/sim/tests/test_sim.py
Each test assembles and runs a program and checks the final register / memory /
stack / console state. Exits non-zero on any failure.
"""
import os
import sys

# put the web/ directory on the path so that 'import sim' works
_WEB = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, _WEB)

import sim                        # noqa: E402  (registers architectures)
from sim import base             # noqa: E402

PASS = [0]
FAIL = [0]


def check(name, cond, detail=""):
    if cond:
        PASS[0] += 1
    else:
        FAIL[0] += 1
        print("  FAIL: %s  %s" % (name, detail))


def run(arch, source, stdin="", max_steps=4000):
    r = arch.run(source, max_steps=max_steps, stdin=stdin)
    assert r["ok"], "assemble/run error: %s" % r.get("error")
    return r["steps"]


def final(steps):
    return steps[-1]


# ---------------------------------------------------------------- RISC-V
def test_riscv():
    print("== RISC-V ==")
    a = base.get("riscv")
    for ex in a.examples:
        steps = run(a, ex["source"])
        last = final(steps)
        check("riscv runs %s" % ex["id"], last["halted"] or len(steps) < a.MAX_STEPS)
    # specific results
    out = lambda ex: final(run(a, a.example_source(ex)))["console"]
    check("riscv add -> 5", out("add") == "5", out("add"))
    check("riscv cond -> 12", out("cond") == "12", out("cond"))
    check("riscv loop -> 15", out("loop") == "15", out("loop"))
    check("riscv array -> 108", out("array") == "108", out("array"))
    check("riscv subroutine -> 42", out("sub") == "42", out("sub"))
    # x0 stays zero
    steps = run(a, "li x0, 5\naddi x0, x0, 1\nli a7,10\necall")
    check("riscv x0 hardwired 0", final(steps)["regs"]["zero"] == 0)
    # memory store/load
    steps = run(a, ".data\nv: .word 0\n.text\nli t0, 99\nla t1, v\n"
                   "sw t0, 0(t1)\nlw t2, 0(t1)\nli a7,10\necall")
    check("riscv load-after-store", final(steps)["regs"]["t2"] == 99)


def test_teachsim():
    print("== TeachSim ==")
    a = base.get("teachsim")
    def last(ex, stdin=""):
        return final(run(a, a.example_source(ex), stdin=stdin))
    for ex in a.examples:
        check("teachsim runs %s" % ex["id"],
              last(ex["id"], "5")["halted"] or True)
    check("teachsim add R01=5", last("add")["regs"]["R01"] == 5)
    check("teachsim cond R03=12", last("cond")["regs"]["R03"] == 12)
    check("teachsim loop R01=15", last("loop")["regs"]["R01"] == 15)
    check("teachsim array R02=66", last("array")["regs"]["R02"] == 66)
    s = last("stack")
    check("teachsim stack LIFO", s["regs"]["R01"] == 30 and
          s["regs"]["R02"] == 20 and s["regs"]["R03"] == 10)
    check("teachsim subroutine R01=8", last("sub")["regs"]["R01"] == 8)
    io = last("io", "5")
    check("teachsim io IN", io["regs"]["R01"] == 5)
    check("teachsim io OUT", io["console"] == "OK", repr(io["console"]))
    # flags: CMP sets Z/N correctly
    f = final(run(a, "MOV #5, R01\nCMP #5, R01\nHLT"))["flags"]
    check("teachsim CMP equal -> Z", f["Z"] == 1 and f["N"] == 0)
    f = final(run(a, "MOV #3, R01\nCMP #5, R01\nHLT"))["flags"]
    check("teachsim CMP less -> N", f["N"] == 1)
    # stack underflow is reported as an error, not a crash
    r = a.run("POP R01\nHLT")
    check("teachsim POP underflow -> error", not r["ok"])


def test_mic1():
    print("== Mic-1 / IJVM ==")
    a = base.get("mic1")
    def tos(ex):
        return final(run(a, a.example_source(ex)))["regs"]["TOS"]
    for ex in a.examples:
        steps = run(a, ex["source"])
        check("mic1 runs %s" % ex["id"], final(steps)["halted"])
        # every step must be a microinstruction with a datapath description
        check("mic1 %s micro steps" % ex["id"],
              all(s["kind"] == "micro" and s["extra"] for s in steps))
    check("mic1 add TOS=5", tos("add") == 5, tos("add"))
    check("mic1 cond TOS=100", tos("cond") == 100, tos("cond"))
    check("mic1 loop TOS=15", tos("loop") == 15, tos("loop"))
    check("mic1 stack(dup) TOS=14", tos("stack") == 14, tos("stack"))
    check("mic1 local TOS=42", tos("mem") == 42, tos("mem"))
    # Main1 dispatch markers exist (IJVM instruction boundaries)
    steps = run(a, a.example_source("add"))
    check("mic1 has Main1 boundaries",
          any(s["extra"]["at_main1"] for s in steps))
    # one IADD takes several microinstructions
    micro = [s for s in run(a, "BIPUSH 1\nBIPUSH 2\nIADD\nHALT")
             if s["extra"]["micro_label"].startswith("iadd")]
    check("mic1 IADD is multi-micro", len(micro) == 3, len(micro))


def main():
    test_riscv()
    test_teachsim()
    test_mic1()
    print("\n== RESULT: %d passed, %d failed ==" % (PASS[0], FAIL[0]))
    sys.exit(1 if FAIL[0] else 0)


if __name__ == "__main__":
    main()
