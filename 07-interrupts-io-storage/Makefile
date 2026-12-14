# Chapter 7 - Interrupts, I/O and Secondary Memory
#
# Python models plus a Linux inspection script; nothing to compile.
#
#   make run        run the models
#   make watch      show your machine's interrupt counters (Linux)

.PHONY: run watch
run:
	@echo "===== io_methods.py ====="; python3 io_methods.py; echo
	@echo "===== storage_time.py ====="; python3 storage_time.py; echo
	@echo "===== raid.py ====="; python3 raid.py

watch:
	./watch_interrupts.sh
