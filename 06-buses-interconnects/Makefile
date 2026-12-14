# Chapter 6 - Buses and Interconnects
#
# These examples are Python calculators and a shell inspection script; there
# is nothing to compile.
#
#   make run        run the calculators
#   make inspect    inspect your machine's buses (Linux)

.PHONY: run inspect
run:
	@echo "===== bus_bandwidth.py ====="; python3 bus_bandwidth.py; echo
	@echo "===== uart.py ====="; python3 uart.py; echo
	@echo "===== arbitration.py ====="; python3 arbitration.py

inspect:
	./inspect_buses.sh
