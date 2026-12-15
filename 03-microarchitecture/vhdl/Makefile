# Chapter 3 VHDL - the Hack CPU and computer (GHDL + GTKWave)
#
#   make test             analyze and run both program testbenches
#   make waves TB=tb_sum  produce tb_sum.vcd for GTKWave
#   make clean
#
# This chapter REUSES the chips from Chapter 2 (../../02-digital-logic/vhdl):
# the CPU is built from reg16, alu16 and pc16; the computer adds rom16 and
# ram16. The Makefile analyzes those sources first, into the same work library.
#
# Requires GHDL (sudo apt install ghdl); waveforms need GTKWave.

GHDL    ?= ghdl
STD     ?= --std=08
WORKDIR ?= build
TB      ?= tb_sum
CH2     := ../../02-digital-logic/vhdl
# Silence harmless "metavalue detected" notes at time 0 (uninitialised signals
# before the first clock edge).
RUNOPTS ?= --ieee-asserts=disable-at-0

CH2_SRCS = \
	$(CH2)/hack_types.vhd \
	$(CH2)/gates.vhd \
	$(CH2)/mux.vhd \
	$(CH2)/adders.vhd \
	$(CH2)/alu.vhd \
	$(CH2)/sequential.vhd \
	$(CH2)/memory.vhd

SRCS = cpu.vhd programs_pkg.vhd computer.vhd tb_computer.vhd

TBS = tb_add tb_sum

.PHONY: analyze test waves clean
analyze:
	@mkdir -p $(WORKDIR)
	$(GHDL) -a $(STD) --workdir=$(WORKDIR) $(CH2_SRCS) $(SRCS)

test: analyze
	@for t in $(TBS); do \
		echo "=== $$t ==="; \
		$(GHDL) --elab-run $(STD) --workdir=$(WORKDIR) $$t $(RUNOPTS) || exit 1; \
	done
	@echo "All Chapter 3 VHDL testbenches passed."

waves: analyze
	$(GHDL) --elab-run $(STD) --workdir=$(WORKDIR) $(TB) $(RUNOPTS) --vcd=$(TB).vcd
	@echo "Waveform written to $(TB).vcd  ->  open it with:  gtkwave $(TB).vcd"

# $(TBS) and e~*.o exist only with the LLVM/GCC backends of GHDL (not mcode).
clean:
	rm -rf $(WORKDIR) *.vcd *.cf $(TBS) e~*.o
