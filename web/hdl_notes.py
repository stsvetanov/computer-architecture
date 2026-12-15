"""
hdl_notes.py - hand-written explanations for the VHDL components.

hdl.py extracts the STRUCTURE (ports, signals, blocks, connections) from the
.vhd files automatically. What a signal *means* cannot be extracted, so it is
written here, keyed by the lower-case entity name:

    "entity": {
        "title":     short human name shown in the diagram header,
        "summary":   what the component does (one or two sentences),
        "structure": how it is built / how signals flow through it,
        "signals":   {signal or port name: explanation},
        "nodes":     {node id: explanation, or {"label": ..., "desc": ...}},
    }

Node ids are the instance label ("u1", "a_reg"), "=<target>" for a concurrent
assignment ("=load_a") and "process_<targets>" for a process; run
`python3 web/hdl.py <entity>` to list them. web/tests/test_hdl.py fails if a
note refers to a signal or node that no longer exists in the VHDL.
"""

_CLK = "Clock. State changes only on its rising edge (0 -> 1)."
_TB_STIM = ("The testbench process: it drives the inputs with a sequence of "
            "values, waits, and checks the outputs with assert statements. "
            "It exists only in simulation - it is not hardware.")

NOTES = {
    # ------------------------------------------------------------ gates
    "nand_gate": {
        "title": "NAND gate (the primitive)",
        "summary": "y = NOT (a AND b). The output is 0 only when both inputs "
                   "are 1. NAND is functionally complete: every other chip in "
                   "this course is built from it.",
        "structure": "This is the only gate described by its behaviour (one "
                     "assignment) instead of by wiring smaller parts - it is "
                     "the bottom of the hierarchy.",
        "signals": {"a": "First input.", "b": "Second input.",
                    "y": "Output: 0 only when a = 1 and b = 1."},
        "nodes": {"=y": {"label": "NAND",
                         "desc": "The whole gate: one concurrent assignment. "
                                 "y is re-evaluated whenever a or b changes."}},
    },
    "not_gate": {
        "title": "NOT gate (inverter)",
        "summary": "y = NOT a, built from one NAND with both inputs tied "
                   "together: a NAND a = NOT a.",
        "structure": "Input a fans out to both NAND inputs.",
        "signals": {"a": "Input.", "y": "Output: the inverse of a."},
        "nodes": {"u": "The single NAND gate; both of its inputs are wired "
                       "to a."},
    },
    "and_gate": {
        "title": "AND gate",
        "summary": "y = a AND b, built as NOT (a NAND b).",
        "structure": "A NAND produces the inverted result on the internal "
                     "wire n; a NOT gate inverts it back.",
        "signals": {"n": "a NAND b - the AND result, inverted.",
                    "y": "Output: 1 only when both inputs are 1."},
        "nodes": {"u1": "Computes a NAND b onto wire n.",
                  "u2": "Inverts n to give the AND result."},
    },
    "or_gate": {
        "title": "OR gate",
        "summary": "y = a OR b, built with De Morgan's law: "
                   "a OR b = (NOT a) NAND (NOT b).",
        "structure": "Each input is inverted, then one NAND combines them.",
        "signals": {"na": "NOT a.", "nb": "NOT b.",
                    "y": "Output: 1 when at least one input is 1."},
        "nodes": {"u1": "Inverts a.", "u2": "Inverts b.",
                  "u3": "NAND of the inverted inputs = OR of the originals."},
    },
    "xor_gate": {
        "title": "XOR gate",
        "summary": "y = a XOR b (1 when the inputs differ), built from the "
                   "classic four-NAND circuit.",
        "structure": "u1 computes nab = a NAND b, which is shared by u2 and "
                     "u3; u4 combines their outputs. Signals travel through "
                     "three gate levels from input to output.",
        "signals": {"nab": "a NAND b; 0 only when both inputs are 1. Shared "
                           "by two gates.",
                    "t1": "a NAND nab: 0 when a = 1 and b = 0.",
                    "t2": "b NAND nab: 0 when b = 1 and a = 0.",
                    "y": "Output: t1 NAND t2 = 1 when exactly one input is 1."},
        "nodes": {"u1": "First level: a NAND b.",
                  "u2": "Detects 'a is 1 but b is not'.",
                  "u3": "Detects 'b is 1 but a is not'.",
                  "u4": "Combines the two cases into the XOR output."},
    },
    # ------------------------------------------------------------ mux
    "mux": {
        "title": "2-to-1 multiplexer",
        "summary": "Chooses which input reaches the output: y = a when "
                   "sel = 0, y = b when sel = 1.",
        "structure": "y = (a AND NOT sel) OR (b AND sel). Each AND gate lets "
                     "one input through only when it is selected; the OR "
                     "merges the two paths (only one is ever active).",
        "signals": {"sel": "Select line: 0 chooses a, 1 chooses b.",
                    "nsel": "NOT sel; enables the a path.",
                    "a_term": "a when sel = 0, otherwise 0.",
                    "b_term": "b when sel = 1, otherwise 0.",
                    "y": "The selected input."},
        "nodes": {"u1": "Inverts sel.", "u2": "Gate for the a path.",
                  "u3": "Gate for the b path.", "u4": "Merges both paths."},
    },
    "dmux": {
        "title": "1-to-2 demultiplexer",
        "summary": "Routes the input d to output a (sel = 0) or output b "
                   "(sel = 1); the other output is 0. The opposite of a mux.",
        "structure": "Two AND gates share the input d; sel enables one of "
                     "them and NOT sel the other.",
        "signals": {"d": "Data input.", "sel": "Selects the destination.",
                    "nsel": "NOT sel; enables output a.",
                    "a": "d when sel = 0, otherwise 0.",
                    "b": "d when sel = 1, otherwise 0."},
        "nodes": {"u1": "Inverts sel.", "u2": "Passes d to a when sel = 0.",
                  "u3": "Passes d to b when sel = 1."},
    },
    "mux16": {
        "title": "16-bit multiplexer",
        "summary": "Sixteen 2-to-1 multiplexers sharing one select line: the "
                   "whole word y is a (sel = 0) or b (sel = 1).",
        "structure": "Written behaviourally as one conditional assignment "
                     "instead of wiring 16 mux instances by hand.",
        "signals": {"sel": "Select line for all 16 bits.",
                    "y": "The selected 16-bit word."},
        "nodes": {"=y": {"label": "MUX x16",
                         "desc": "Conditional assignment: a synthesiser turns "
                                 "it into 16 one-bit multiplexers."}},
    },
    # ------------------------------------------------------------ adders
    "half_adder": {
        "title": "Half adder",
        "summary": "Adds two bits: sum = a XOR b, carry = a AND b.",
        "structure": "Both gates see the same two inputs; XOR gives the low "
                     "bit of the sum, AND detects 1 + 1 = 10 (binary).",
        "signals": {"sum": "Low bit of a + b.",
                    "carry": "1 when a = b = 1 (the sum does not fit in one "
                             "bit)."},
        "nodes": {"u1": "XOR: the sum bit.", "u2": "AND: the carry bit."},
    },
    "full_adder": {
        "title": "Full adder",
        "summary": "Adds three bits (a, b and a carry-in) and produces a sum "
                   "bit and a carry-out - one column of a multi-bit addition.",
        "structure": "Two half adders in a chain: ha1 adds a + b, ha2 adds "
                     "the carry-in to that partial sum. A carry out of either "
                     "half adder is a carry out of the column (OR).",
        "signals": {"cin": "Carry in from the column to the right.",
                    "s1": "Partial sum a XOR b.",
                    "c1": "Carry from a + b.",
                    "c2": "Carry from s1 + cin.",
                    "sum": "Sum bit of this column.",
                    "cout": "Carry out to the next column: c1 OR c2 (they are "
                            "never both 1)."},
        "nodes": {"ha1": "First half adder: a + b.",
                  "ha2": "Second half adder: adds the carry-in.",
                  "orc": "Combines the two possible carries."},
    },
    "add16": {
        "title": "16-bit ripple-carry adder",
        "summary": "Adds two 16-bit words with sixteen full adders, one per "
                   "bit. The final carry out is discarded (arithmetic wraps "
                   "around modulo 2^16).",
        "structure": "A generate loop creates 16 copies of the full adder. "
                     "Bit i takes a(i), b(i) and carry(i) and produces sum(i) "
                     "and carry(i+1), so the carry ripples from bit 0 to bit "
                     "15. The longest path through the circuit is this carry "
                     "chain.",
        "signals": {"carry": "The carry chain: carry(i) enters bit i, "
                             "carry(i+1) leaves it. carry(0) is tied to 0.",
                    "sum": "a + b (low 16 bits)."},
        "nodes": {"=carry": {"label": "0",
                             "desc": "Nothing is carried into bit 0."},
                  "fa": {"label": "fa (x16)",
                         "desc": "One full adder per bit position, created by "
                                 "the generate loop. Open it and change the "
                                 "bit index to see a different column."}},
    },
    "inc16": {
        "title": "16-bit incrementer",
        "summary": "y = a + 1, an add16 whose second operand is the constant "
                   "1. The program counter uses this operation every cycle.",
        "structure": "Reuses add16 unchanged; input b is tied to the "
                     "constant 'one'.",
        "signals": {"y": "a + 1."},
        "nodes": {"u": "The adder; its b input is the constant 1."},
    },
    # ------------------------------------------------------------ ALU
    "alu16": {
        "title": "Hack ALU",
        "summary": "Computes one of 18 functions of x and y, chosen by six "
                   "control bits, and reports whether the result is zero "
                   "(zr) or negative (ng).",
        "structure": "A fixed pipeline of five stages, each switched by one "
                     "or two control bits: condition x (zx, nx), condition y "
                     "(zy, ny), add or AND (f), optionally invert (no). "
                     "Subtraction needs no subtractor: with two's complement, "
                     "x - y = NOT(NOT x + y).",
        "signals": {
            "x": "First operand (in the CPU: always the D register).",
            "y": "Second operand (in the CPU: the A register or RAM[A]).",
            "zx": "Zero x: replace x with 0.",
            "nx": "Negate x: invert every bit (after zx).",
            "zy": "Zero y: replace y with 0.",
            "ny": "Negate y: invert every bit (after zy).",
            "f": "Function: 1 = add, 0 = bitwise AND.",
            "no": "Negate output: invert every bit of the result.",
            "x1": "x after the zx stage (x or 0).",
            "x2": "x after the nx stage - the value that is actually used.",
            "y1": "y after the zy stage (y or 0).",
            "y2": "y after the ny stage - the value that is actually used.",
            "fres": "x2 + y2 or x2 AND y2, selected by f.",
            "outv": "The final result, after the optional inversion.",
            "result": "The ALU output.",
            "zr": "Status flag: 1 when the result is 0.",
            "ng": "Status flag: 1 when the result is negative (its sign "
                  "bit, bit 15, is 1).",
        },
        "nodes": {
            "=x1": {"label": "zero?", "desc": "Multiplexer: 0 when zx = 1, otherwise x."},
            "=x2": {"label": "invert?", "desc": "Multiplexer: NOT x1 when nx = 1, otherwise x1."},
            "=y1": {"label": "zero?", "desc": "Multiplexer: 0 when zy = 1, otherwise y."},
            "=y2": {"label": "invert?", "desc": "Multiplexer: NOT y1 when ny = 1, otherwise y1."},
            "=fres": {"label": "+ / AND", "desc": "Both the sum and the AND are available; f selects one."},
            "=outv": {"label": "invert?", "desc": "Multiplexer: NOT fres when no = 1, otherwise fres."},
            "=result": "Connects the internal result to the output port.",
            "=zr": {"label": "= 0 ?", "desc": "Compares all 16 result bits with zero."},
            "=ng": {"label": "bit 15", "desc": "Taps the sign bit of the result."},
        },
    },
    # ------------------------------------------------------------ sequential
    "dff": {
        "title": "D flip-flop",
        "summary": "The basic memory element: on every rising clock edge it "
                   "copies d to q and holds it until the next edge.",
        "structure": "A clocked process stores one bit in the internal signal "
                     "'state'; q simply shows it. Between clock edges, changes "
                     "of d have no effect - look for this in the waveform.",
        "signals": {"clk": _CLK, "d": "Data input: the value to remember.",
                    "state": "The stored bit.",
                    "q": "Output: the value d had at the last rising edge."},
        "nodes": {"process_state": {"label": "on rising clk",
                                    "desc": "Runs once per rising clock edge: state <= d."},
                  "=q": "Connects the stored bit to the output."},
    },
    "bit_reg": {
        "title": "1-bit register",
        "summary": "A flip-flop with a load enable: on a rising clock edge it "
                   "stores d if load = 1, otherwise it keeps its value.",
        "structure": "Same as the D flip-flop, plus an 'if load' test inside "
                     "the clocked process.",
        "signals": {"clk": _CLK, "load": "Write enable.",
                    "state": "The stored bit.", "q": "The stored bit."},
        "nodes": {"process_state": {"label": "on rising clk",
                                    "desc": "If load = 1 the bit is replaced by d; otherwise nothing is assigned, so it is remembered."}},
    },
    "reg16": {
        "title": "16-bit register",
        "summary": "Stores one 16-bit word. On a rising clock edge it takes "
                   "the value of d if load = 1; otherwise it holds. The CPU's "
                   "A and D registers are two of these.",
        "structure": "Sixteen 1-bit registers sharing clk and load, written "
                     "as one clocked process on a 16-bit signal.",
        "signals": {"clk": _CLK,
                    "load": "Write enable: 1 = store d on the next edge.",
                    "d": "Word to store.", "state": "The stored word.",
                    "q": "The stored word (always visible)."},
        "nodes": {"process_state": {"label": "on rising clk",
                                    "desc": "If load = 1: state <= d. Otherwise the register holds."},
                  "=q": "Connects the stored word to the output."},
    },
    "pc16": {
        "title": "Program counter",
        "summary": "A 16-bit register that can also count. Priority on each "
                   "rising clock edge: reset (to 0), else load (jump to d), "
                   "else inc (next instruction), else hold.",
        "structure": "One clocked process with an if / elsif chain; the order "
                     "of the tests is the priority. The +1 is an incrementer "
                     "(inc16) fed by the register's own output - a feedback "
                     "loop through the register.",
        "signals": {"clk": _CLK,
                    "reset": "Highest priority: go to address 0.",
                    "load": "Jump: load the address on d.",
                    "inc": "Advance to the next address (state + 1).",
                    "d": "Jump target.", "state": "The current count.",
                    "q": "The current count."},
        "nodes": {"process_state": {"label": "on rising clk",
                                    "desc": "reset -> 0; else load -> d; else inc -> state + 1; else hold. It reads its own state to compute state + 1."}},
    },
    # ------------------------------------------------------------ memory
    "ram16": {
        "title": "RAM (read/write memory)",
        "summary": "An array of 16-bit words. Reading is immediate: q always "
                   "shows the word at 'address'. Writing happens on the "
                   "rising clock edge when load = 1.",
        "structure": "The array 'mem' is the state. A clocked process writes "
                     "one word; a separate combinational assignment reads. "
                     "Because the read is combinational, the CPU can read "
                     "RAM[A] and write the result back in the same cycle.",
        "signals": {"clk": _CLK, "load": "Write enable.",
                    "address": "Selects the word to read and to write.",
                    "d": "Word to write.",
                    "mem": "The memory contents (2^addr_bits words).",
                    "q": "The word currently stored at 'address'."},
        "nodes": {"process_mem": {"label": "write on rising clk",
                                  "desc": "If load = 1: mem(address) <= d."},
                  "=q": {"label": "read",
                         "desc": "Combinational read: q follows address (and the stored data) without waiting for the clock."}},
    },
    "rom16": {
        "title": "ROM (program memory)",
        "summary": "Read-only memory holding the program. q is the "
                   "instruction stored at 'address'; addresses past the end "
                   "of the program read as 0.",
        "structure": "A combinational process indexes the constant array "
                     "'program' (a generic, fixed when the computer is built). "
                     "There is no clock and no write port.",
        "signals": {"address": "Instruction address (the program counter).",
                    "program": "The program: an array of 16-bit instructions "
                               "supplied by the testbench.",
                    "q": "The instruction at 'address'."},
        "nodes": {"process_q": {"label": "lookup",
                                "desc": "Runs whenever address changes: q <= program(address)."}},
    },
    # ------------------------------------------------------------ CPU
    "hack_cpu": {
        "title": "Hack CPU",
        "summary": "Executes one 16-bit instruction per clock cycle. It is "
                   "three Chapter 2 chips - two registers (A, D), the ALU and "
                   "the program counter - plus a decoder that turns the "
                   "instruction bits into control signals.",
        "structure": "Datapath: D and (A or M) enter the ALU; the ALU result "
                     "can be stored in A, D and/or memory. Control: bit 15 "
                     "selects the instruction type (is_c); the ddd bits "
                     "create the load/write enables; the jjj bits and the ALU "
                     "flags decide whether the PC jumps to A. Everything "
                     "between the registers is combinational, so the new "
                     "values are ready before the next rising clock edge "
                     "stores them.",
        "signals": {
            "clk": _CLK,
            "reset": "Restart the program: forces the PC to 0.",
            "instruction": "The instruction being executed (from ROM[pc]). "
                           "A-instruction: 0vvvvvvvvvvvvvvv. C-instruction: "
                           "111a cccccc ddd jjj.",
            "inm": "M: the data-memory word at address A (RAM[A]).",
            "outm": "Value to write to memory: the ALU result.",
            "writem": "Memory write enable: C-instruction with destination "
                      "bit d3 (instruction(3)) set.",
            "addressm": "Data-memory address: always the A register.",
            "pc": "Address of the next instruction to fetch.",
            "is_c": "1 for a C-instruction (instruction(15) = 1), 0 for an "
                    "A-instruction. It gates every other control signal.",
            "a_in": "Input of A: the instruction itself (A-instruction, "
                    "'@value') or the ALU result (C-instruction).",
            "a_out": "The A register: an address or a constant.",
            "d_out": "The D register: the data operand.",
            "alu_y": "The ALU's y operand: A, or M when the 'a' bit "
                     "(instruction(12)) is 1.",
            "alu_out": "The ALU result of this instruction.",
            "load_a": "Write A: every A-instruction, or a C-instruction "
                      "with destination bit d1 (instruction(5)).",
            "load_d": "Write D: C-instruction with destination bit d2 "
                      "(instruction(4)).",
            "zr": "ALU flag: result = 0.",
            "ng": "ALU flag: result < 0.",
            "pos": "Result > 0: neither zero nor negative.",
            "jump": "1 when a C-instruction's jump condition is true: "
                    "(j1 and ng) or (j2 and zr) or (j3 and pos).",
            "load_pc": "Jump: load A into the PC (= jump).",
            "inc_pc": "No jump: advance to pc + 1 (= NOT jump).",
            "pc_full": "The 16-bit counter; the low 15 bits are the pc "
                       "output.",
        },
        # Diagram grid {node: [column, row]}: datapath on the top row, the
        # next-instruction (jump / PC) logic on the second row.
        "layout": {
            "=is_c": [1, 0],
            "=a_in": [2, 0], "=load_a": [2, 0], "=load_d": [2, 0],
            "a_reg": [3, 0], "d_reg": [3, 0],
            "=alu_y": [4, 0],
            "alu": [5, 0],
            "=outm": [6, 0], "=writem": [6, 0], "=addressm": [6, 0],
            "=pos": [2, 1], "=jump": [3, 1],
            "=load_pc": [4, 1], "=inc_pc": [4, 1],
            "pc_reg": [5, 1], "=pc": [6, 1],
            "port:pc": [7, 1], "port:reset": [0, 1],
        },
        "nodes": {
            "=is_c": {"label": "bit 15", "desc": "Decoder, step 1: the top instruction bit tells A- and C-instructions apart."},
            "=a_in": {"label": "MUX", "desc": "Selects what can be written into A: the instruction (A-instruction) or the ALU result."},
            "=load_a": {"label": "decode", "desc": "Control logic for the A register's write enable."},
            "a_reg": "The A register (a reg16). It holds a constant or an address and drives addressM.",
            "=load_d": {"label": "decode", "desc": "Control logic for the D register's write enable."},
            "d_reg": "The D register (a reg16): the data register, always the ALU's x input.",
            "=alu_y": {"label": "MUX", "desc": "Selects the ALU's second operand: A or M (memory), using the instruction's 'a' bit."},
            "alu": "The Chapter 2 ALU. Its six control inputs are wired straight to instruction bits 11..6 - no decoding is needed.",
            "=outm": "The ALU result is offered to memory on every cycle; writeM decides whether it is stored.",
            "=addressm": "Memory is always addressed by A (low 15 bits).",
            "=writem": {"label": "decode", "desc": "Control logic for the memory write enable."},
            "=pos": {"label": "> 0 ?", "desc": "Derives 'positive' from the two ALU flags."},
            "=jump": {"label": "jump?", "desc": "Compares the three jump bits (instruction 2..0) with the ALU flags ng / zr / pos."},
            "=load_pc": "A taken jump loads the PC.",
            "=inc_pc": {"label": "NOT", "desc": "Without a jump the PC counts up."},
            "pc_reg": "The program counter (a pc16). Jump target = A.",
            "=pc": "The low 15 bits of the counter leave the CPU as pc.",
        },
    },
    "computer": {
        "title": "Hack computer (CPU + ROM + RAM)",
        "summary": "The complete machine that runs a program: instruction "
                   "memory, the CPU and data memory.",
        "structure": "Two loops through the CPU. Fetch loop: pc -> ROM "
                     "address -> instruction -> CPU -> next pc. Data loop: A "
                     "(addressM) -> RAM address -> inM -> CPU -> outM / "
                     "writeM -> RAM. Only the registers, the PC and the RAM "
                     "change on the clock edge; the ROM and all logic are "
                     "combinational.",
        "signals": {
            "clk": _CLK, "reset": "Restarts the program at address 0.",
            "instr": "The instruction read from ROM at address pc.",
            "inm": "RAM[A]: data read from memory into the CPU.",
            "c_outm": "Data the CPU wants to write to RAM (the ALU result).",
            "c_writem": "RAM write enable from the CPU.",
            "c_addressm": "RAM address from the CPU (the A register). The "
                          "RAM here uses the low 8 bits.",
            "c_pc": "The program counter: address of the instruction in ROM.",
            "outm": "Debug copy of c_outM for the testbench.",
            "writem": "Debug copy of c_writeM for the testbench.",
            "addressm": "Debug copy of c_addressM for the testbench.",
            "pc": "Debug copy of c_pc for the testbench.",
        },
        # Diagram grid: ROM -> CPU -> RAM, left to right (fetch, execute, store).
        "layout": {
            "rom": [1, 0], "cpu": [2, 0], "ram": [3, 0],
            "=outm": [4, 0], "=writem": [4, 0], "=addressm": [4, 0], "=pc": [4, 0],
        },
        "nodes": {
            "rom": "Instruction memory: holds the program, addressed by pc.",
            "cpu": "The processor. Open it to see the datapath and the control signals.",
            "ram": "Data memory (256 words): read at address A, written when writeM = 1.",
        },
    },
    # ------------------------------------------------------------ testbenches
    "tb_gates": {
        "title": "Testbench: elementary gates",
        "summary": "Drives the same inputs a, b into all five gates and "
                   "checks every row of their truth tables.",
        "nodes": {"stimulus": _TB_STIM},
    },
    "tb_mux": {
        "title": "Testbench: multiplexers",
        "summary": "Exercises mux, dmux and mux16 for both values of sel.",
        "nodes": {"stimulus": _TB_STIM},
    },
    "tb_adders": {
        "title": "Testbench: adders",
        "summary": "Checks the full adder exhaustively and add16 / inc16 "
                   "with a set of 16-bit values.",
        "nodes": {"stimulus": _TB_STIM},
    },
    "tb_alu": {
        "title": "Testbench: ALU",
        "summary": "Applies x, y and the six control bits for each Hack ALU "
                   "operation and checks result, zr and ng.",
        "nodes": {"stimulus": _TB_STIM,
                  "dut": "The device under test: the ALU."},
    },
    "tb_sequential": {
        "title": "Testbench: flip-flop, register, PC",
        "summary": "Generates a clock and checks that dff, reg16 and pc16 "
                   "change only on rising edges and obey load / reset / inc.",
        "nodes": {"stimulus": _TB_STIM},
    },
    "tb_memory": {
        "title": "Testbench: RAM and ROM",
        "summary": "Writes two RAM words and reads them back; reads a small "
                   "ROM, including an address past its end.",
        "nodes": {"stimulus": _TB_STIM},
    },
    "tb_add": {
        "title": "Testbench: program 'add' (2 + 3)",
        "summary": "Builds the computer with the program PROG_ADD, generates "
                   "clock and reset, and checks that RAM[0] receives 5.",
        "nodes": {"stimulus": _TB_STIM,
                  "dut": "The whole computer running the program."},
    },
    "tb_sum": {
        "title": "Testbench: program 'sum' (1 + 2 + ... + 5)",
        "summary": "Builds the computer with the looping program PROG_SUM, "
                   "generates clock and reset, and checks the final sum.",
        "nodes": {"stimulus": _TB_STIM,
                  "dut": "The whole computer running the program."},
    },
}
