# Chapter 2 VHDL (GHDL + GTKWave)
#
#   make test            analyze and run every self-checking testbench
#   make waves TB=tb_alu produce tb_alu.vcd and tell you how to open it
#   make clean
#
# Requires GHDL (sudo apt install ghdl). Waveforms are viewed with GTKWave
# (sudo apt install gtkwave). See ../../docs/SETUP.md for full setup, including
# how to run GTKWave under WSL.

GHDL    ?= ghdl
STD     ?= --std=08
WORKDIR ?= build
TB      ?= tb_alu            # default target for `make waves`
# Silence the harmless "metavalue detected" notes from uninitialised signals
# during the first simulation delta (time 0).
RUNOPTS ?= --ieee-asserts=disable-at-0

# Design sources, in dependency order (a unit must be analyzed before any
# unit that instantiates it).
SRCS = \
	hack_types.vhd \
	gates.vhd \
	mux.vhd \
	adders.vhd \
	alu.vhd \
	sequential.vhd \
	memory.vhd

TB_SRCS = \
	tb_gates.vhd tb_mux.vhd tb_adders.vhd \
	tb_alu.vhd tb_sequential.vhd tb_memory.vhd

TBS = tb_gates tb_mux tb_adders tb_alu tb_sequential tb_memory

.PHONY: analyze test waves clean
analyze:
	@mkdir -p $(WORKDIR)
	$(GHDL) -a $(STD) --workdir=$(WORKDIR) $(SRCS) $(TB_SRCS)

test: analyze
	@for t in $(TBS); do \
		echo "=== $$t ==="; \
		$(GHDL) --elab-run $(STD) --workdir=$(WORKDIR) $$t $(RUNOPTS) || exit 1; \
	done
	@echo "All Chapter 2 VHDL testbenches passed."

waves: analyze
	$(GHDL) --elab-run $(STD) --workdir=$(WORKDIR) $(TB) $(RUNOPTS) --vcd=$(TB).vcd
	@echo "Waveform written to $(TB).vcd  ->  open it with:  gtkwave $(TB).vcd"

# $(TBS) and e~*.o exist only with the LLVM/GCC backends of GHDL (not mcode).
clean:
	rm -rf $(WORKDIR) *.vcd *.cf $(TBS) e~*.o
