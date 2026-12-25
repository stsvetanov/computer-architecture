"""
runner.py - run a predefined command safely.

Security model (see also experiments.py):
  * Commands are passed as an argv LIST and executed WITHOUT a shell
    (shell=False), so there is no shell interpretation of metacharacters.
  * Only commands assembled by the experiment registry from VALIDATED
    parameters ever reach this module; the web layer never passes user text
    straight through.
  * Every run has a wall-clock TIMEOUT and, on Linux, CPU-time and
    address-space (memory) RLIMITs applied in the child before exec.
  * Output is captured and truncated to a maximum size.

This is dependency-free (standard library only).
"""
from __future__ import annotations

import os
import signal
import subprocess
import time

try:
    import resource          # POSIX only
except ImportError:          # pragma: no cover
    resource = None

MAX_OUTPUT = 256 * 1024      # cap captured stdout/stderr (bytes)


MAX_NEW_TASKS = 256          # processes + threads a run may add


def _user_task_count():
    """Count the processes and threads this user already has (0 if unknown)."""
    uid = os.getuid()
    total = 0
    try:
        pids = [d for d in os.listdir("/proc") if d.isdigit()]
    except OSError:          # no /proc (e.g. macOS)
        return 0
    for pid in pids:
        try:
            with open("/proc/%s/status" % pid, "rb") as f:
                fields = dict(line.split(b":", 1) for line in f if b":" in line)
            if int(fields[b"Uid"].split()[0]) == uid:
                total += int(fields[b"Threads"])
        except (OSError, KeyError, ValueError, IndexError):
            continue         # the process ended while we were looking
    return total


def _limits(cpu_seconds, mem_bytes):
    """Return a preexec_fn that caps CPU time, memory and new processes."""
    if resource is None:
        return None

    # RLIMIT_NPROC is compared with ALL tasks of the user, not only with the
    # children of this run. A fixed cap would make every fork fail (EAGAIN,
    # "cc: Resource temporarily unavailable") on a busy desktop, so allow
    # MAX_NEW_TASKS on top of what is already running.
    nproc = _user_task_count() + MAX_NEW_TASKS
    hard = resource.getrlimit(resource.RLIMIT_NPROC)[1]
    if hard != resource.RLIM_INFINITY:
        nproc = min(nproc, hard)

    def apply():
        # New session so we can kill the whole group on timeout.
        os.setsid()
        try:
            resource.setrlimit(resource.RLIMIT_CPU,
                               (cpu_seconds, cpu_seconds + 1))
        except (ValueError, OSError):
            pass
        if mem_bytes:
            try:
                resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
            except (ValueError, OSError):
                pass
        try:
            resource.setrlimit(resource.RLIMIT_NPROC, (nproc, nproc))
        except (ValueError, OSError):
            pass
    return apply


def run(argv, cwd, timeout=30, mem_mb=1024):
    """Run argv (a list) in cwd. Returns a result dict.

    Never raises for a non-zero exit or a timeout; those are reported in the
    returned dict instead.
    """
    if not isinstance(argv, (list, tuple)) or not argv:
        raise ValueError("argv must be a non-empty list")

    mem_bytes = mem_mb * 1024 * 1024 if mem_mb else 0
    start = time.monotonic()
    try:
        proc = subprocess.Popen(
            list(argv),
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            preexec_fn=_limits(timeout, mem_bytes),
            close_fds=True,
        )
    except FileNotFoundError as e:
        return {"ok": False, "returncode": None, "timed_out": False,
                "stdout": "", "stderr": "command not found: %s" % e,
                "duration": 0.0}

    timed_out = False
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        # Kill the whole process group (setsid above makes pid == pgid).
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            proc.kill()
        out, err = proc.communicate()

    duration = time.monotonic() - start
    out = (out or b"")[:MAX_OUTPUT].decode("utf-8", "replace")
    err = (err or b"")[:MAX_OUTPUT].decode("utf-8", "replace")
    return {
        "ok": (not timed_out) and proc.returncode == 0,
        "returncode": proc.returncode,
        "timed_out": timed_out,
        "stdout": out,
        "stderr": err,
        "duration": round(duration, 3),
    }


def run_sequence(commands, cwd, timeout=30, mem_mb=1024):
    """Run several argv lists in order, stopping at the first failure.

    Returns the combined result (ok only if all succeeded).
    """
    combined_out, combined_err = [], []
    total = 0.0
    for argv in commands:
        r = run(argv, cwd, timeout=timeout, mem_mb=mem_mb)
        total += r["duration"]
        if r["stdout"]:
            combined_out.append(r["stdout"])
        if r["stderr"]:
            combined_err.append(r["stderr"])
        if not r["ok"]:
            r["stdout"] = "\n".join(combined_out)
            r["stderr"] = "\n".join(combined_err)
            r["duration"] = round(total, 3)
            return r
    return {"ok": True, "returncode": 0, "timed_out": False,
            "stdout": "\n".join(combined_out),
            "stderr": "\n".join(combined_err),
            "duration": round(total, 3)}
