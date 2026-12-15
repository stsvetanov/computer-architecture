# Development environment for the Computer Architecture examples.
#
# One image serves three purposes:
#   * `docker compose up --build`   starts the web laboratory (see compose.yaml)
#   * VS Code "Reopen in Container" uses it as a Dev Container
#                                   (see .devcontainer/devcontainer.json)
#   * `docker compose run --rm lab bash` gives an interactive shell
#
# It contains every toolchain the chapters use: GCC/G++/Make (with OpenMP),
# NASM, Python 3 (+ NumPy, Flask), GHDL, Open MPI, the RISC-V cross-compiler
# and QEMU user-mode emulation, plus GDB for debugging.
#
# Not included on purpose:
#   * gtkwave - a desktop GUI; use the browser waveform viewer instead
#               (or copy the .vcd file to the host and open it there).
#   * perf    - must match the host kernel and needs extra privileges, which
#               this container deliberately does not have.

FROM ubuntu:24.04

# The UID/GID of the non-root user. 1000 matches the first user on most Linux
# systems, so files created in the bind-mounted repository belong to you.
# Override if yours differ:  docker compose build --build-arg USER_UID=$(id -u)
ARG USERNAME=student
ARG USER_UID=1000
ARG USER_GID=1000

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Toolchains, one group per line. --no-install-recommends keeps the image small.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        build-essential gdb \
        nasm \
        python3 python3-numpy python3-flask \
        ghdl \
        openmpi-bin libopenmpi-dev \
        gcc-riscv64-linux-gnu libc6-dev-riscv64-cross qemu-user \
        binutils procps util-linux file less git ca-certificates sudo \
 && rm -rf /var/lib/apt/lists/*

# Ubuntu 24.04 images ship a user "ubuntu" with UID 1000; remove it so our own
# user can take that UID. Then create the non-root user (reusing the group if
# USER_GID already exists in the image, e.g. 100 "users"). Passwordless sudo
# lets students install extra packages inside their own Dev Container (e.g.
# valgrind); the container itself is still unprivileged.
RUN if id ubuntu >/dev/null 2>&1; then userdel --remove ubuntu; fi \
 && if ! getent group "${USER_GID}" >/dev/null; then \
        groupadd --gid "${USER_GID}" "${USERNAME}"; fi \
 && useradd --uid "${USER_UID}" --gid "${USER_GID}" --create-home \
            --shell /bin/bash "${USERNAME}" \
 && echo "${USERNAME} ALL=(root) NOPASSWD:ALL" > "/etc/sudoers.d/${USERNAME}" \
 && chmod 0440 "/etc/sudoers.d/${USERNAME}"

# Open MPI inside a container: allow more ranks than cores (`mpirun -np 4` on a
# small VM) and disable the shared-memory single-copy mechanism, which needs
# ptrace permissions that unprivileged containers do not have.
ENV OMPI_MCA_rmaps_base_oversubscribe=1 \
    OMPI_MCA_btl_vader_single_copy_mechanism=none

# A copy of the repository makes the image usable on its own. compose.yaml and
# the Dev Container bind-mount your checkout over /workspace, so your edits on
# the host are what actually runs.
RUN install -d -o "${USER_UID}" -g "${USER_GID}" /workspace
WORKDIR /workspace
COPY --chown=${USER_UID}:${USER_GID} . /workspace

USER ${USERNAME}

EXPOSE 8000

# Default: start the web laboratory, listening on all interfaces *inside* the
# container. compose.yaml publishes it on the host's localhost only.
CMD ["make", "web", "CA_WEB_HOST=0.0.0.0", "CA_WEB_PORT=8000"]
