# Setup, development and troubleshooting

This guide has everything beyond the [Quick Start](../README.md#quick-start):
installing the tools, the four ways to set up the environment (Docker Compose,
VS Code Dev Containers, Windows with WSL 2, native Linux), building, testing
and debugging the examples, the VHDL flow, the web laboratory, performance
caveats in containers and VMs, and troubleshooting.

## Contents

- [Prerequisites](#prerequisites) (mandatory vs optional)
- [Setting up the environment](#setting-up-the-environment): four options
  - [Option 1: Docker Compose](#option-1-docker-compose)
  - [Option 2: VS Code Dev Containers (recommended)](#option-2-vs-code-dev-containers-recommended)
  - [Option 3: Windows with WSL 2](#option-3-windows-with-wsl-2)
  - [Option 4: Native Linux (Ubuntu/Debian)](#option-4-native-linux-ubuntudebian)
  - [Installing the toolchains](#installing-the-toolchains) (options 3 and 4)
  - [Getting the repository](#getting-the-repository)
  - [Verifying your installation](#verifying-your-installation)
- [Building and running the examples](#building-and-running-the-examples)
- [Testing and debugging](#testing-and-debugging)
- [Performance measurements in containers and virtual machines](#performance-measurements-in-containers-and-virtual-machines)
- [VHDL (GHDL + GTKWave)](#vhdl-ghdl--gtkwave)
- [Web interface (`make web`)](#web-interface-make-web)
- [Graphical apps under WSL](#graphical-apps-under-wsl)
- [Working on a remote Linux host over SSH](#working-on-a-remote-linux-host-over-ssh)
- [Troubleshooting](#troubleshooting)
  - [Docker and Dev Containers](#docker-and-dev-containers)

## Prerequisites

The experiments are written for **Linux**, because the measurement tools the
course uses (`perf`, `/proc`, `objdump`, `lscpu`, `valgrind`) are Linux tools,
and the VHDL flow uses the Linux-friendly GHDL/GTKWave. There are four ways to
get such an environment (details in
[Setting up the environment](#setting-up-the-environment)):

| Option | You install | Best for |
|--------|-------------|----------|
| 1. Docker Compose | Git + Docker | running the web laboratory with one command |
| 2. VS Code Dev Containers | Git + Docker + VS Code | **interactive development** (recommended) |
| 3. Windows with WSL 2 | WSL 2 + the tools below | Windows users who prefer a native Linux shell |
| 4. Native Linux | the tools below | accurate performance measurements, `perf` |

With options 1 and 2 **all tools below are already included** in the container
image, except GTKWave (a desktop GUI — use the browser waveform viewer) and
`perf` (see [performance measurements](#performance-measurements-in-containers-and-virtual-machines)).
With options 3 and 4 you install them yourself. On macOS most C/Python examples
also run natively, with the Linux-only tools noted per chapter — but Docker is
the easier route there.

### Mandatory (needed by most chapters)

| Tool | Used for | Install (Ubuntu/Debian) |
|------|----------|--------------------------|
| `gcc`, `g++`, `make` | C/C++ in almost every chapter; OpenMP is built into GCC | `build-essential` |
| `python3` | simulators and calculators in every chapter | `python3` |

### Optional (per chapter; install when you reach them)

| Tool | Used for | Install |
|------|----------|---------|
| `nasm` | Ch 5 x86-64 addressing-modes example | `nasm` |
| `ghdl` | Ch 2 & 3 VHDL simulation | `ghdl` |
| `gtkwave` | viewing VHDL waveforms | `gtkwave` |
| `perf` | Ch 3,4,8,11 hardware counters | `linux-tools-generic` (see notes) |
| `valgrind`, `hwloc` | Ch 4 cachegrind / `lstopo` | `valgrind hwloc` |
| Open MPI | Ch 10 MPI example | `openmpi-bin libopenmpi-dev` |
| RISC-V GCC + QEMU | Ch 13 assembly | `gcc-riscv64-linux-gnu qemu-user` |
| NumPy | Ch 11 BLAS comparison | `pip install numpy` |
| Flask | web interface (optional; stdlib fallback otherwise) | `python3-flask` |

Nothing except `gcc`/`make`/`python3` is required to get started; each optional
tool only affects the examples that name it, and every chapter README says which
ones it needs.

## Setting up the environment

Pick **one** of the four options. Options 1 and 2 use the same container image
(defined once in the [`Dockerfile`](../Dockerfile)), so they give every student the
same compilers, simulators and libraries. Options 3 and 4 install the tools
directly on Linux.

| File | Purpose |
|------|---------|
| [`Dockerfile`](../Dockerfile) | the development environment: Ubuntu 24.04 + GCC/G++/Make (OpenMP), NASM, Python 3 + NumPy + Flask, GHDL, Open MPI, RISC-V GCC + QEMU, GDB; runs as the non-root user `student` |
| [`compose.yaml`](../compose.yaml) | starts the web laboratory with `docker compose up`; mounts your checkout at `/workspace` |
| [`.devcontainer/devcontainer.json`](../.devcontainer/devcontainer.json) | VS Code Dev Container: reuses the `Dockerfile`, adds extensions and port forwarding |
| [`.vscode/tasks.json`](../.vscode/tasks.json), [`.vscode/launch.json`](../.vscode/launch.json) | VS Code build/test tasks and debug configurations (work in all four options) |
| [`.dockerignore`](../.dockerignore) | keeps Git data, documentation media and build artifacts out of the image |

### Option 1: Docker Compose

The quickest way to run the web laboratory, and a convenient shell with every
toolchain.

**Prerequisites**

- **Git**.
- **Docker** with the Compose plugin (`docker compose version` should work):
  - Windows: [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)
    with the **WSL 2 backend** (the default). 8 GB RAM or more is recommended.
  - macOS: [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/).
  - Linux: [Docker Engine](https://docs.docker.com/engine/install/) and the
    `docker-compose-plugin` package; add yourself to the `docker` group
    (`sudo usermod -aG docker $USER`, then log out and back in).

**Start the web laboratory**

```bash
git clone https://github.com/stsvetanov/computer-architecture.git computer-architecture
cd computer-architecture
docker compose up --build        # first run: builds the image (a few minutes)
```

Open <http://localhost:8000>. Stop with **Ctrl+C**, then `docker compose down`
to remove the stopped container. Run it in the background with
`docker compose up -d` (stop with `docker compose down`, read the log with
`docker compose logs -f`).

**Your files are shared with the container.** The repository folder is
bind-mounted at `/workspace`, so anything you edit on the host — a C file, a
VHDL testbench, a simulator program in `web/` — is used inside the container
immediately, without rebuilding the image. Binaries and waveforms the container
produces appear in your folder on the host too (they are git-ignored). Rebuild
the image (`docker compose up --build`) only when the `Dockerfile` changes.

**Compile, run and simulate in a shell**

```bash
docker compose run --rm lab bash         # a shell as user "student" in /workspace
make build-all                           # compile every C chapter
make -C 04-caches-memory-hierarchy run   # run one chapter's examples
make vhdl-test                           # GHDL testbenches
make -C 02-digital-logic/vhdl waves TB=tb_alu   # write tb_alu.vcd
make test                                # all regression tests
exit
```

You can also run a single command without an interactive shell:
`docker compose run --rm lab make test`. Note that `docker compose run` does
not publish port 8000, so start the web laboratory with `docker compose up`
rather than `make web` inside this shell. Both can run at the same time: the
shell works on the same files.

**Security.** The container runs as an unprivileged, non-root user, is not
started with `--privileged`, cannot gain new privileges (`no-new-privileges`),
and publishes port 8000 on the host's `127.0.0.1` only, so the laboratory is not
reachable from other machines on the network.

**Linux hosts: file ownership.** The container user has UID/GID 1000, the usual
first user on Linux, so files it creates in `/workspace` belong to you. If
`id -u` prints something else, build with your own IDs:

```bash
USER_UID=$(id -u) USER_GID=$(id -g) docker compose up --build
```

### Option 2: VS Code Dev Containers (recommended)

The recommended setup for interactive development: VS Code runs on your
computer, while the terminal, compilers, debugger and language servers run in
the same container image as Option 1.

**Prerequisites**

- Git and Docker, as in [Option 1](#option-1-docker-compose) (Docker must be
  running).
- [Visual Studio Code](https://code.visualstudio.com/) with the
  **Dev Containers** extension (`ms-vscode-remote.remote-containers`).

**Open the repository in the container**

1. Clone the repository and open the folder in VS Code
   (`code computer-architecture`, or *File → Open Folder…*).
2. VS Code asks *"Folder contains a Dev Container configuration file. Reopen
   folder to develop in a container?"* — choose **Reopen in Container**.
   (Or press **F1** and run **Dev Containers: Reopen in Container**.)
3. The first time, VS Code builds the image (a few minutes) and installs these
   extensions inside the container:

   | Language | Extension |
   |----------|-----------|
   | C and C++ (IntelliSense, GDB debugging) | `ms-vscode.cpptools` |
   | Python (+ debugger) | `ms-python.python`, `ms-python.debugpy` |
   | VHDL (errors, hover, go-to-definition) | `hbohlin.vhdl-ls` (configured by [`vhdl_ls.toml`](../vhdl_ls.toml)) |
   | x86-64 assembly (NASM/GAS) and RISC-V assembly | `13xforever.language-x86-64-assembly`, `zhwu95.riscv` |
   | Makefiles | `ms-vscode.makefile-tools` |

4. The setup log ends with a short list of the installed tools
   ([`.devcontainer/welcome.sh`](../.devcontainer/welcome.sh)). Open a terminal
   (**Ctrl+`**): you are user `student` in `/workspace`, which *is* your
   cloned folder on the host. `sudo` works here, so you can add packages for
   yourself (`sudo apt update && sudo apt install -y valgrind`); they last
   until the container is rebuilt.

**Work from VS Code**

| To… | Do this |
|-----|---------|
| compile everything | **Ctrl+Shift+B** (task *Build all chapters*) or `make build-all` |
| run the chapter of the open file | *Terminal → Run Task… → Run current chapter* |
| run all regression tests | *Terminal → Run Task… → Run all tests* or `make test` |
| run the VHDL testbenches | task *VHDL: run testbenches* or `make vhdl-test` |
| write a waveform | open a file in a `vhdl/` folder, task *VHDL: write waveform (VCD)* |
| start the web laboratory | task *Web laboratory* or `make web`, then open <http://localhost:8000> |
| debug a C program | open a single-file example (e.g. `08-virtual-memory/page_faults.c`), set a breakpoint, **F5** → *C: debug current file (gdb)* |
| debug a Python program | open it, **F5** → *Python: current file* |
| debug the web backend | **F5** → *Python: web laboratory* |

Port **8000** is forwarded automatically: when the web laboratory starts, VS
Code shows a notification and <http://localhost:8000> works in your browser.
The *Ports* panel lists the forwarded ports.

To get the latest environment after the `Dockerfile` or
`.devcontainer/devcontainer.json` changes, run **Dev Containers: Rebuild
Container**. To leave the container, run **Dev Containers: Reopen Folder
Locally**.

> **Windows tip.** Bind mounts from the Windows filesystem (`C:\...`) are
> slower than the Linux filesystem. For the best build speed, clone the
> repository *inside WSL* (e.g. `~/computer-architecture` in the Ubuntu
> terminal), run `code .` there, and then choose **Reopen in Container**. This
> needs Docker Desktop's WSL integration for that distribution
> (*Settings → Resources → WSL integration*).

### Option 3: Windows with WSL 2

WSL 2 runs a real Ubuntu kernel inside Windows. It is the recommended way to use
this repository on Windows **without** containers.

1. **Install WSL 2 with Ubuntu.** Open **PowerShell as Administrator** and run:

   ```powershell
   wsl --install -d Ubuntu
   ```

   This enables the required Windows features, installs Ubuntu, and may ask you
   to **reboot**. (On older Windows builds, if `wsl --install` is not available,
   update Windows first, or see Microsoft's WSL install docs.)

2. **Create your Linux user.** After reboot, an "Ubuntu" terminal opens and asks
   for a new UNIX username and password. Remember this password — it is what
   `sudo` will ask for.

3. **Confirm you are on version 2:**

   ```powershell
   wsl -l -v        # STATE Running/Stopped, VERSION should be 2
   ```

   If it says VERSION 1, run `wsl --set-version Ubuntu 2`.

4. **Update the package list** inside the Ubuntu terminal:

   ```bash
   sudo apt update && sudo apt upgrade -y
   ```

5. Open the Ubuntu terminal whenever you work on the repo (Start menu → "Ubuntu",
   or run `wsl` from PowerShell, or use the Windows Terminal app's Ubuntu tab).

> **Where are my files?** Your Windows drives are mounted under `/mnt`, e.g.
> `C:\Users\You\Documents` is `/mnt/c/Users/You/Documents`. For best performance,
> keep the repository in the **Linux** filesystem (e.g. `~/computer-architecture`)
> rather than under `/mnt/c`.

Then [install the toolchains](#installing-the-toolchains),
[get the repository](#getting-the-repository) and
[verify the installation](#verifying-your-installation).

### Option 4: Native Linux (Ubuntu/Debian)

The most faithful environment for performance measurements (hardware counters,
real CPU topology) — see
[below](#performance-measurements-in-containers-and-virtual-machines).
Nothing special — just open a terminal and update:

```bash
sudo apt update && sudo apt upgrade -y
```

(Other distributions work too; replace `apt` with your package manager and the
package names may differ slightly, e.g. `dnf install gcc gcc-c++ make` on
Fedora.)

Then install the toolchains as described next. You can still use VS Code: open
the folder normally and the shared tasks and debug configurations in
`.vscode/` work as in Option 2 (install the extensions listed in its table).

### Installing the toolchains

*Options 3 and 4 only — the container image of options 1 and 2 already has
everything.* The same commands work in WSL 2 Ubuntu and native Ubuntu/Debian.

**Mandatory:**

```bash
sudo apt install -y build-essential python3 python3-pip
```

`build-essential` provides `gcc`, `g++`, `make` and the standard headers;
OpenMP support (`-fopenmp`) is already part of GCC.

**Optional — install as you reach each chapter (or all at once):**

```bash
# Chapter 5 (assembly) and the VHDL hardware track (chapters 2–3):
sudo apt install -y nasm ghdl gtkwave

# Chapter 10 (MPI):
sudo apt install -y openmpi-bin libopenmpi-dev

# Chapter 13 (RISC-V assembly):
sudo apt install -y gcc-riscv64-linux-gnu qemu-user

# Chapters 4/11 analysis tools:
sudo apt install -y valgrind hwloc

# Chapter 11 BLAS comparison:
pip install numpy          # or: sudo apt install python3-numpy
```

**`perf`** (Chapters 3, 4, 8, 11) is special:

- Native Linux: `sudo apt install linux-tools-common linux-tools-$(uname -r)`.
- **WSL 2:** the generic package often does not match the WSL kernel. `perf`
  may be unavailable or limited inside WSL; the examples still run and print
  their own timings — the `perf` commands are an optional "go further" step. If
  you need accurate hardware counters, run those on a **native Linux** machine
  (ideally not inside a VM). Each affected example works fine without `perf`.

### Getting the repository

```bash
# from your Linux home directory (recommended for speed):
cd ~
git clone https://github.com/stsvetanov/computer-architecture.git computer-architecture
cd computer-architecture
```

- **From WSL**, you can also open the folder in VS Code with `code .` (install
  the "WSL" extension when prompted), which gives you a Windows editor driving
  the Linux toolchain.
- If you keep the repo on your Windows drive, reach it from WSL at
  `/mnt/c/Users/<you>/Documents/Code/computer-architecture` — but prefer the
  Linux filesystem for build speed.

The repository uses only **relative paths**, so it works from any location and
any username.

### Verifying your installation

In the container (options 1 and 2) everything is installed; `make test` is the
quickest full check. On WSL or native Linux, run this to see what is present
(missing optional tools are fine):

```bash
for t in gcc g++ make python3 nasm ghdl gtkwave mpicc \
         riscv64-linux-gnu-gcc qemu-riscv64 perf valgrind; do
  if command -v "$t" >/dev/null 2>&1; then
    printf '  %-24s %s\n' "$t" "$(command -v "$t")"
  else
    printf '  %-24s MISSING\n' "$t"
  fi
done
```

Then confirm the mandatory tools actually build and run something:

```bash
make build-all     # compiles all C/C++ chapters; prints "compiled successfully"
make vhdl-test     # if GHDL is installed: runs all VHDL testbenches
```

## Building and running the examples

Each chapter has its own `Makefile`. The common pattern:

```bash
cd 04-caches-memory-hierarchy
make run          # build and run that chapter's examples
make clean        # remove binaries
```

Python examples run directly:

```bash
python3 01-introduction/difference_engine.py
```

Shell inspection scripts (Linux):

```bash
./01-introduction/cpu_info.sh
```

From the repository root:

```bash
make build-all    # compile every C/C++ chapter (good toolchain check)
make vhdl-test    # analyze + run every VHDL testbench (needs GHDL)
make test         # all regression tests (see below)
make clean-all    # remove all build output
```

These commands are the same in all four setup options. With Docker Compose,
run them in `docker compose run --rm lab bash`; in a Dev Container, in the VS
Code terminal.

Extra chapter tools:

```bash
make -C 05-isa-data-stack-heap run      # x86-64 assembly (NASM)
make -C 10-parallel-programming mpi && mpirun -np 4 ./10-parallel-programming/mpi_reduce
make -C 13-riscv run                    # RISC-V assembly under QEMU
```

> **A note on measurements.** Every timing in a chapter README is an *example*
> from one particular machine, not a target to hit. Your numbers will differ
> with your CPU, caches and compiler — explaining *why* is the point. Run timing
> experiments on a quiet machine and prefer the **best of several runs** (see
> `11-performance/timing_pitfalls.c`). In containers and virtual machines, read
> [the limitations below](#performance-measurements-in-containers-and-virtual-machines).

## Testing and debugging

**Regression tests.** `make test` runs four suites and stops at the first
failure (exit code non-zero):

| Target | What it checks |
|--------|----------------|
| `make test-sim` | the RISC-V, TeachSim and Mic-1/IJVM simulators of the web laboratory (`web/sim/tests/test_sim.py`) |
| `make test-web` | both web-server backends — Flask and the dependency-free standard-library server — serve the pages and route every API request, including all four architectures (`web/tests/test_server.py`; the Flask half is skipped if Flask is not installed) |
| `make test-cli` | builds and runs every chapter's command-line examples (`make run` in each chapter, including RISC-V under QEMU) |
| `make vhdl-test` | every self-checking GHDL testbench (Chapters 2 and 3) |

Optional tools that are missing are skipped by the chapters (for example the
RISC-V examples when QEMU is not installed); in the container nothing is
missing.

**Debugging C** with GDB from a terminal:

```bash
cd 04-caches-memory-hierarchy
gcc -g -O0 -Wall -I../common -o /tmp/transpose transpose.c
gdb /tmp/transpose          # (gdb) break main, run, next, print i, bt, quit
```

In VS Code, open a single-file C example, set a breakpoint and press **F5**
(*C: debug current file (gdb)*): it rebuilds the file with `-g -O0` and starts
GDB. Python programs use *Python: current file*. Multi-file and MPI programs (e.g.
Chapter 5's NASM example) are built with their `Makefile`; debug them with
`gdb ./addressing` after adding `-g` (`make CFLAGS="-g -O0 -I../common"`).

**Debugging VHDL** is done with assertions and waveforms: a failing testbench
stops with the failing chip and case; `make waves TB=...` writes a `.vcd` you
can inspect in the web laboratory, GTKWave, or a VS Code VCD viewer extension.

## Performance measurements in containers and virtual machines

Docker Desktop (Windows, macOS), WSL 2 and cloud VMs all run your programs
inside a **virtual machine**; Docker on Linux runs them in a **container** that
shares the host kernel. Functional results (outputs, simulations, testbenches)
are identical everywhere, but **performance measurements are not**:

| What | Native Linux | Container on Linux | Docker Desktop / WSL 2 / VM |
|------|--------------|--------------------|-----------------------------|
| **Hardware performance counters** (`perf stat`, cycles, cache/branch misses) | yes (with `perf_event_paranoid` set appropriately) | blocked by Docker's default security profile; would need extra privileges, which this setup deliberately avoids | usually unavailable or limited to a few events; counts include hypervisor effects |
| **CPU topology** (`lscpu`, `nproc`, `/sys/devices/system/cpu`, `09-parallel-architectures/topology.py`) | the real machine | the real machine, but `--cpus` limits are *not* reflected in `nproc` | the VM's **virtual** CPUs — core/thread/socket layout and cache sizes may be invented or simplified |
| **Cache measurements** (Chapter 4 pointer chase, Chapter 12 cache timing) | reliable | reliable (same CPU) but noisy if the host is busy | the latency curve keeps its shape, but plateaus blur: other host/VM activity shares the caches, and reported cache sizes may not match reality |
| **Memory bandwidth and latency** (Chapters 4, 8, 11) | reliable | close to native | lower and more variable; the VM's RAM limit can cause swapping for large sizes |
| **Timers** (`clock_gettime`) | stable | stable | usually fine, occasionally jumps after host sleep or under load |
| **Threads and OpenMP/MPI scaling** (Chapters 9–10) | reliable | reliable within the container's CPU limit | limited by the number of CPUs given to the VM (Docker Desktop → *Settings → Resources*) |

**Practical advice**

- Treat container/VM timings as **relative**: comparisons on the same machine
  (row- vs column-major, blocked vs naive matmul, 1 vs 4 threads) remain
  meaningful; absolute numbers are not.
- Run each measurement **several times** and take the best; close other
  programs; plug in laptops (power saving changes the clock speed).
- Give Docker Desktop enough CPUs and memory for the parallel and memory
  chapters.
- For **hardware counters** (`perf`) and accurate cache/bandwidth figures, use
  **native Linux** (Option 4) on real hardware. The examples always print their
  own timings, so every chapter still works without `perf`.
- Do not run the container with `--privileged` just to enable `perf`: it gives
  the container full control of the host.

## VHDL (GHDL + GTKWave)

The hardware track (Chapters 2 and 3) describes real circuits in standard IEEE
VHDL, simulates them with **GHDL**, and shows the signals in **GTKWave**.

**Install:**

```bash
sudo apt install -y ghdl gtkwave
ghdl --version      # confirm it is installed
```

**Run the self-checking testbenches** (no GUI needed — this is pure text):

```bash
make -C 02-digital-logic/vhdl test     # gates, mux, adders, ALU, registers, memory
make -C 03-microarchitecture/vhdl test # the CPU running real programs
# or both at once, from the root:
make vhdl-test
```

Each testbench prints a line ending in `correct`/`passed`, or stops at the first
failing assertion and tells you which chip and case failed.

**Generate and view a waveform:**

```bash
cd 02-digital-logic/vhdl
make waves TB=tb_alu        # writes tb_alu.vcd
gtkwave tb_alu.vcd          # opens the GTKWave GUI (see WSL notes below)
```

`TB=` can be any testbench in that folder (`tb_gates`, `tb_adders`, `tb_alu`,
`tb_sequential`, `tb_memory`, and in Chapter 3 `tb_add`, `tb_sum`). In GTKWave,
drag signals from the left panel into the wave window.

Under the hood these use:

```bash
ghdl -a --std=08 *.vhd                 # analyze (compile) the sources
ghdl --elab-run --std=08 tb_alu        # elaborate + run a testbench
ghdl --elab-run --std=08 tb_alu --vcd=tb_alu.vcd   # ...and dump a waveform
```

## Web interface (`make web`)

For a headless, browser-based alternative to GTKWave — and an interactive
platform for other experiments — the repository includes a small web interface
in [`web/`](../web/).

```bash
make web            # starts the server on http://localhost:8000
```

Open <http://localhost:8000> in a browser and pick an experiment. It runs the
repository's real tools (GHDL, the compiled benchmarks, the chapter Python
modules) and visualises the results: **VHDL waveforms** (digital signals and
buses, binary/decimal/hex, zoom, pan, time cursor), the **Hack CPU stepped
cycle by cycle**, the **cache simulator**, **address translation**, **Amdahl's
law**, the **roofline model**, the **RISC-V decoder**, and more, organised by
chapter.

**Backend.** The preferred backend is **Flask**
(`pip install -r web/requirements.txt`, or `sudo apt install python3-flask`). If
Flask is not installed, `make web` automatically falls back to a server built
on the Python **standard library**, so it works with **zero extra packages** —
ideal for headless and remote hosts.

**WSL 2.** `localhost` is shared with Windows, so after `make web` inside WSL
just open <http://localhost:8000> in your Windows browser — no X server, WSLg
or port forwarding needed. From PowerShell or Command Prompt you can also run
`wsl make web` in the repository folder: it runs `make web` in your default
WSL distribution, in that same folder. This needs at least `make` and
`python3` installed in WSL (see [Installing the toolchains](#installing-the-toolchains));
experiments that use GHDL or GCC need those too. For speed, prefer a clone
inside the Linux filesystem (`~/`) and run `make web` from the Ubuntu
terminal.

**Docker / Dev Containers.** `docker compose up` starts the interface with
everything installed (Flask included) — see [Option 1](#option-1-docker-compose).
Inside the container the server listens on all interfaces, which is necessary
for Docker's port mapping, but `compose.yaml` publishes it on the host's
`127.0.0.1` only. In a Dev Container, run `make web` and VS Code forwards port
8000 for you.

**Remote host (SSH port forwarding).** Run the interface on the server and
tunnel the port to your machine:

```bash
# on your laptop:
ssh -L 8000:localhost:8000 user@remote-host
# on the remote host:
cd computer-architecture && make web
# then open http://localhost:8000 locally
```

The server **binds to localhost only** and never runs arbitrary commands: it
executes a fixed set of predefined experiments with validated parameters,
execution timeouts, and resource limits (see
[`web/README.md`](../web/README.md#security-model) for the full security model and
instructions).

## Graphical apps under WSL

GTKWave is a GUI program. There are two easy ways to run it from WSL:

- **WSLg (recommended, Windows 11 / recent Windows 10).** Modern WSL includes
  **WSLg**, which runs Linux GUI apps directly — just run `gtkwave file.vcd` and
  a window appears. Update WSL if nothing shows up: in PowerShell run
  `wsl --update`, then `wsl --shutdown`, and reopen Ubuntu.

- **A Windows X server (older setups).** Install
  [VcXsrv](https://sourceforge.net/projects/vcxsrv/) on Windows (start it with
  "Disable access control" checked), then in WSL:

  ```bash
  export DISPLAY=$(ip route list default | awk '{print $3}'):0   # WSL2 host IP
  gtkwave tb_alu.vcd
  ```

  Add that `export DISPLAY=...` line to `~/.bashrc` to make it permanent.

- **No GUI at all?** You do not need one to *verify* the hardware: `make test`
  checks everything with assertions in text. The waveform is only for looking.
  You can also generate the `.vcd` on any machine and open it in GTKWave later,
  including on native Windows (GTKWave has a Windows build).

## Working on a remote Linux host over SSH

Everything here runs **headless** (no GUI) on a remote server — useful for a lab
machine or a cloud VM.

```bash
ssh you@server
git clone https://github.com/stsvetanov/computer-architecture.git computer-architecture
cd computer-architecture
sudo apt install -y build-essential python3 ghdl        # etc.
make build-all
make vhdl-test                                           # text only, no GUI
```

To **inspect a waveform** generated on the server, you have three options:

1. **Generate remotely, view locally (simplest).** Produce the `.vcd` on the
   server and copy it to your own machine:

   ```bash
   # on the server:
   make -C 02-digital-logic/vhdl waves TB=tb_alu
   # on your local machine:
   scp you@server:~/computer-architecture/02-digital-logic/vhdl/tb_alu.vcd .
   gtkwave tb_alu.vcd
   ```

2. **X11 forwarding.** Connect with `ssh -X you@server` (or `-Y`), ensure the
   server has `xauth` installed, then run `gtkwave tb_alu.vcd` remotely and the
   window appears on your machine (needs an X server locally: WSLg/native Linux
   provide one; on Windows use VcXsrv). This can be slow over a slow link.

3. **VS Code Remote-SSH.** Edit and run on the server from your local VS Code;
   use option 1 to view waveforms.

For long simulations, run them under `tmux` or `nohup` so they survive a dropped
connection.

## Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| `gcc: command not found` | Install `build-essential` (`sudo apt install build-essential`). |
| `make: command not found` | Same — `build-essential` includes `make`. |
| `nasm: command not found` (Ch 5) | `sudo apt install nasm`, or run `make no-asm` to skip that one example. |
| `ghdl: command not found` (Ch 2/3 VHDL) | `sudo apt install ghdl`. |
| GHDL error about VHDL version/operators | These sources use VHDL-2008; the Makefiles already pass `--std=08`. If you call GHDL by hand, add `--std=08`. |
| `gtkwave` opens nothing under WSL | Run `wsl --update` then `wsl --shutdown` (enables WSLg), or set up VcXsrv and `DISPLAY` (see [Graphical apps under WSL](#graphical-apps-under-wsl)). |
| `perf: command not found` / "not supported" in WSL | `perf` is often unavailable in WSL; the examples still run without it. Use native Linux for hardware counters. |
| `mpicc: command not found` (Ch 10) | `sudo apt install openmpi-bin libopenmpi-dev`; it is optional. |
| `riscv64-linux-gnu-gcc: not found` (Ch 13) | `sudo apt install gcc-riscv64-linux-gnu qemu-user`; the Python decoder works without it. |
| `ModuleNotFoundError: numpy` (Ch 11) | `pip install numpy`; it is optional (only the BLAS comparison). |
| Builds are very slow under WSL | The repo is probably on `/mnt/c`. Move it into the Linux filesystem (`~/`). |
| `Permission denied: ./script.sh` | `chmod +x script.sh`, or run it as `bash script.sh`. |
| `sudo` asks for a password you don't remember (WSL) | Reset via PowerShell: `wsl -u root`, then `passwd <yourname>`. |
| A C timing example prints ~0 or wildly varying times | Build with optimisation as the Makefile does (`-O2`); read `11-performance/timing_pitfalls.c`. |

### Docker and Dev Containers

| Symptom | Cause / fix |
|---------|-------------|
| `Cannot connect to the Docker daemon` / `failed to connect to the docker API` | Docker is not running. Start Docker Desktop (Windows/macOS) and wait until it says *Engine running*; on Linux run `sudo systemctl start docker`. |
| `permission denied ... /var/run/docker.sock` (Linux) | Add yourself to the `docker` group: `sudo usermod -aG docker $USER`, then log out and back in. |
| `Bind for 127.0.0.1:8000 failed: port is already allocated` | Something else uses port 8000 — often `make web` running natively or an old container (`docker compose down`). Or pick another host port: `CA_WEB_PORT=8080 docker compose up`, then open <http://localhost:8080>. |
| <http://localhost:8000> does not load | Wait for `web interface running at` in the log; check `docker compose ps` (status `healthy`) and `docker compose logs`. Use `localhost`, not the container's IP. In a Dev Container, start `make web` first and check the *Ports* panel. |
| My edits are not visible in the container | Make sure you started Compose from (or opened in VS Code) the same folder you are editing: `docker compose run --rm lab ls` should list your files. Only changes to the `Dockerfile` need a rebuild. |
| `Permission denied` when the container writes files (Linux host) | Your UID is not 1000: rebuild with `USER_UID=$(id -u) USER_GID=$(id -g) docker compose up --build`. In Dev Containers this is automatic. |
| `/usr/bin/env: 'bash\r': No such file or directory` | A script got Windows (CRLF) line endings. The repository's `.gitattributes` keeps LF; if you copied files from elsewhere, run `sed -i 's/\r$//' file.sh`. |
| Builds and `make` are slow on Windows | Files on `C:\` are shared with the Docker VM through a slower bridge. Clone the repository inside WSL (`~/`) and run Docker/VS Code from there (enable Docker Desktop's *WSL integration* for your distribution). |
| Image build fails while downloading packages | A network or proxy problem: retry `docker compose build --no-cache`, or configure the proxy in Docker Desktop → *Settings → Resources → Proxies*. |
| Apple Silicon (arm64) Mac: Chapter 5 `addressing` or the x86-64 assembly listings fail | Those examples are x86-64 specific. Build an x86-64 image instead (slower, emulated): `DOCKER_DEFAULT_PLATFORM=linux/amd64 docker compose up --build`. |
| *Reopen in Container* is not offered in VS Code | Install the **Dev Containers** extension and make sure Docker is running, then **F1 → Dev Containers: Reopen in Container**. If the build fails, **F1 → Dev Containers: Show Container Log**. |
| `perf` / `sudo` does not work in the Compose container | By design: the container is unprivileged and `no-new-privileges` disables `sudo`. Use the Dev Container (where `sudo apt install ...` works for extra packages) or native Linux for `perf`. |
| Disk space runs out | Remove old images and build cache: `docker system prune` (and `docker builder prune`). |

**Known platform limitations of the container setup**

- **Apple Silicon / arm64:** the image builds natively for arm64, but this
  configuration has only been tested on x86-64. The x86-64 examples (Chapter 5
  NASM, Chapter 12 `flush_reload_timing`, x86 assembly listings) need an
  emulated `linux/amd64` image (see above). GHDL on arm64 uses a different
  backend, which writes one executable per testbench (git-ignored, removed by
  `make clean`).
- **Rootless Docker and Podman** map container UIDs differently: files may
  appear on the host under a large "subordinate" UID. With Podman, run with
  `--userns=keep-id`; with rootless Docker, files created by container root are
  yours, but the `student` user's are not.
- **SELinux hosts (Fedora, RHEL):** bind mounts need a label — change the
  volume in `compose.yaml` to `.:/workspace:z`.
- **No GUI and no `perf` in the container:** use the browser waveform viewer
  instead of GTKWave, and native Linux for hardware counters (see
  [performance measurements](#performance-measurements-in-containers-and-virtual-machines)).
- **`/proc` and `/sys` show the VM** under Docker Desktop and WSL 2: the
  interrupt, bus and CPU-vulnerability scripts (Chapters 6, 7, 12) describe the
  virtual machine, not your physical computer.

