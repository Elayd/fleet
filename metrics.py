"""Read-only local data sources for Fleet. Poll these outside the render loop."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time


def _run(*args, cwd=None, timeout=4):
    env = dict(os.environ, LC_ALL="C", GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    env.pop("GH_REPO", None)
    return subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, encoding="utf-8", errors="replace",
                          timeout=timeout)


def _mac_cpu():
    # The first row averages since boot. The second covers the last second.
    rows = _run("iostat", "-c", "2", "-w", "1").stdout.splitlines()
    return 100 - float(rows[-1].split()[rows[1].split().index("id")])


def _mac_ram():
    stats = _run("vm_stat").stdout
    page_size = int(re.search(r"page size of (\d+)", stats)[1])
    pages = dict(re.findall(r"^([^:\n]+):\s+(\d+)", stats, re.M))
    # Approximate application, wired and compressed memory, excluding file cache.
    used = sum(int(pages[name]) for name in
               ("Anonymous pages", "Pages wired down", "Pages occupied by compressor"))
    return used * page_size * 100 / int(_run("sysctl", "-n", "hw.memsize").stdout)


def _linux_cpu():
    def ticks():
        values = list(map(int, Path("/proc/stat").read_text().splitlines()[0].split()[1:9]))
        return sum(values), values[3] + values[4]

    total, idle = ticks()
    time.sleep(0.5)
    new_total, new_idle = ticks()
    return 100 * (1 - (new_idle - idle) / (new_total - total))


def _linux_ram():
    stats = Path("/proc/meminfo").read_text()
    fields = dict(re.findall(r"^(\w+):\s+(\d+)", stats, re.M))
    return 100 * (1 - int(fields["MemAvailable"]) / int(fields["MemTotal"]))


def machine() -> tuple[float | None, float | None]:
    """CPU and used RAM percentages. Each missing reading becomes None."""
    def sample(read):
        try:
            return min(100.0, max(0.0, read()))
        except (OSError, subprocess.TimeoutExpired, LookupError, TypeError,
                ValueError, ZeroDivisionError):
            return None

    if sys.platform == "darwin":
        return sample(_mac_cpu), sample(_mac_ram)
    if sys.platform == "linux":
        return sample(_linux_cpu), sample(_linux_ram)
    return None, None


def cron() -> list[str]:
    """List current user's schedules and executables, omitting all arguments."""
    result = _run("crontab", "-l")
    if result.returncode:
        if result.returncode == 1 and "no crontab for" in result.stderr.lower():
            return []
        raise RuntimeError("Cannot read crontab")

    rows = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or re.match(r"\w+\s*=", line):
            continue
        count = 1 if line.startswith("@") else 5
        parts = line.split(None, count)
        if len(parts) != count + 1:
            continue
        # Reject malformed schedule fields before showing them as labels.
        schedule = " ".join(parts[:-1])
        if not re.fullmatch(r"[@a-zA-Z0-9 *,/~\-]+", schedule):
            continue
        label = "job"
        try:
            command = shlex.split(parts[-1])[0]
            if re.fullmatch(r"[a-zA-Z0-9_./+\-]+", command):
                label = Path(command).name
        except (ValueError, IndexError):
            pass
        rows.append(f"{schedule}  {label}")
    return rows


def prs(paths: list[str]) -> list[str]:
    """Read each unique worktree's current PR, deduplicating by full URL."""
    seen = set()
    rows = {}
    failed = False
    for path in dict.fromkeys(paths):
        if not path or not Path(path).is_dir():
            continue
        repo = _run("git", "rev-parse", "--show-toplevel", cwd=path)
        if repo.returncode:
            if "not a git repository" not in repo.stderr:
                failed = True
            continue
        root = repo.stdout.strip()
        if not root or root in seen:
            continue
        seen.add(root)
        try:
            result = _run("gh", "pr", "view", "--json", "url,number,title,state,isDraft",
                          cwd=root, timeout=8)
        except FileNotFoundError:
            raise RuntimeError("Install gh for PRs") from None
        except subprocess.TimeoutExpired:
            failed = True
            continue
        if result.returncode:
            if "no pull requests found" not in result.stderr.lower():
                failed = True
            continue
        pr = json.loads(result.stdout)
        state = "DRAFT" if pr["isDraft"] and pr["state"] == "OPEN" else pr["state"]
        title = "".join(c if c.isprintable() else " " for c in pr["title"])
        rows[pr["url"]] = f"#{pr['number']} {state}  {title}"
    if failed and not rows:
        raise RuntimeError("PR lookup unavailable")
    return list(rows.values()) + (["Some PRs unavailable"] if failed else [])
