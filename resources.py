"""Host resource admission for Fleet jobs."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import time

GIB = 1024 ** 3
ACTIVE = {"starting", "running", "stopping", "integrating"}

def memory_bytes(value):
    value = str(value).lower()
    return int(value[:-1]) * {"m": 1024 ** 2, "g": GIB}[value[-1]]

def _command(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL).strip()

def docker_other_memory(rows):
    """Measure running containers other than lanes already charged by reservation."""
    ids = _command("docker", "ps", "-q", "--no-trunc").splitlines()
    if not ids:
        return 0
    owned = {r["id"]: r.get("container", "fleet-" + r["id"]) for r in rows if r["status"] in ACTIVE}
    other = []
    for cid in ids:
        label = _command("docker", "inspect", "-f", '{{index .Config.Labels "dev.fleet.lane"}}', cid)
        name = _command("docker", "inspect", "-f", "{{.Name}}", cid).lstrip("/")
        if owned.get(label) != name:
            other.append(cid)
    if not other:
        return 0
    stats = _command("docker", "stats", "--no-stream", "--format", "{{json .}}", *other)
    lines = stats.splitlines()
    if len(lines) != len(other):
        raise ValueError("Incomplete Docker memory statistics")
    total = 0
    for line in lines:
        usage = json.loads(line)["MemUsage"].split("/")[0].strip()
        match = re.fullmatch(r"([0-9.]+)\s*([KMGT]?i?B)", usage, re.I)
        if not match:
            raise ValueError("Invalid Docker memory statistics")
        unit = match.group(2).lower()
        power = {"b": 0, "kb": 1, "kib": 1, "mb": 2, "mib": 2,
                 "gb": 3, "gib": 3, "tb": 4, "tib": 4}[unit]
        total += float(match.group(1)) * (1024 if "i" in unit else 1000) ** power
    return total


def measure(rows=()):
    disk = shutil.disk_usage(Path.home()).free / GIB
    try:
        pressure = _command("memory_pressure")
        elevated = "System-wide memory free percentage:" not in pressure or int(pressure.split("System-wide memory free percentage:")[1].split("%")[0].strip()) < 20
    except (OSError, subprocess.SubprocessError, ValueError):
        # Linux hosts expose PSI; sustained reclaim indicates pressure.
        try:
            line = Path("/proc/pressure/memory").read_text().splitlines()[0]
            elevated = float(line.split("avg10=")[1].split()[0]) > 0
        except (OSError, IndexError, ValueError):
            elevated = True
    try:
        docker_memory = (int(_command("docker", "info", "--format", "{{.MemTotal}}")) - docker_other_memory(rows)) / GIB
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        docker_memory = 0
    try:
        cpu = sum(float(v.replace(",", ".")) for v in _command("ps", "-A", "-o", "%cpu=").split()) / (os.cpu_count() or 1)
    except (OSError, subprocess.SubprocessError, ValueError):
        cpu = 100
    return dict(disk=disk, memory_pressure=elevated, docker_memory=docker_memory, cpu=cpu)

def cpu_duration(path, cpu, now=None):
    now = time.time() if now is None else now
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    threshold = float(os.environ.get("FLEET_MAX_CPU_PERCENT", "85"))
    # A gap in sampling cannot establish sustained pressure.
    start = data.get("start", now) if cpu > threshold and data.get("high") and 0 <= now - data.get("last", 0) <= 5 else now
    path.write_text(json.dumps({"start": start, "last": now, "high": cpu > threshold}))
    return now - start if cpu > threshold else 0

def reasons(rows, candidate, duration, snapshot=None, slot_memory=0):
    m = snapshot if snapshot is not None else measure()
    disk_min = float(os.environ.get("FLEET_MIN_DISK_GIB", "20"))
    reserve = float(os.environ.get("FLEET_DOCKER_RESERVE_GIB", "1"))
    cpu_max = float(os.environ.get("FLEET_MAX_CPU_PERCENT", "85"))
    cpu_seconds = float(os.environ.get("FLEET_CPU_SECONDS", "60"))
    result = []
    if m["disk"] < disk_min:
        result.append(f"free disk below {disk_min:g} GiB")
    if m["memory_pressure"]:
        result.append("elevated memory pressure")
    used = sum(memory_bytes(r.get("profile", {}).get("memory", "2g")) for r in rows if r["status"] in ACTIVE) + slot_memory
    wanted = memory_bytes(candidate.get("profile", {}).get("memory", "2g"))
    if m["docker_memory"] * GIB - used - wanted < reserve * GIB:
        result.append(f"Docker memory reserve below {reserve:g} GiB")
    if m["cpu"] > cpu_max and duration >= cpu_seconds:
        result.append(f"CPU above {cpu_max:g}% for {cpu_seconds:g} seconds")
    return result

def retained_usage(paths):
    result = {}
    for name, path in paths.items():
        path = Path(path)
        total = 0
        if path.is_file() and not path.is_symlink():
            total = path.stat().st_size
        elif path.is_dir() and not path.is_symlink():
            for root, dirs, files in os.walk(path, followlinks=False):
                dirs[:] = [d for d in dirs if not (Path(root) / d).is_symlink()]
                for file in files:
                    p = Path(root) / file
                    try:
                        if not p.is_symlink(): total += p.stat().st_size
                    except OSError:
                        pass
        result[name] = total
    return result
