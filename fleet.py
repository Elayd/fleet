#!/usr/bin/env python3
"""Fleet sidebar for a running Herdr session."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import threading
import time

import metrics
import lane
import panel

STATE = Path.home() / ".local/state/fleet/state.json"


def herdr(*args):
    proc = subprocess.run(["herdr", *args], capture_output=True, text=True, timeout=5)
    if not proc.stdout.strip():
        if proc.returncode:
            raise RuntimeError(proc.stderr.strip() or "Herdr unavailable")
        return {}
    response = json.loads(proc.stdout)
    if "error" in response:
        raise RuntimeError(response["error"]["message"])
    return response["result"]


def snapshot():
    return herdr("api", "snapshot")["snapshot"]


def open_panel(target):
    snap = snapshot()
    panes = {p["pane_id"] for p in snap["panes"]}
    if target is None:
        target = os.environ.get("HERDR_PANE_ID")
        if target not in panes:
            target = snap.get("focused_pane_id")
    if target not in panes:
        raise RuntimeError("No matching Herdr pane")
    result = herdr("pane", "split", target, "--direction", "right",
                   "--ratio", "0.67", "--no-focus")
    pane = result["pane"]["pane_id"]
    command = shlex.join(["exec", sys.executable, str(Path(__file__).resolve())])
    try:
        herdr("pane", "run", pane, command)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Check pane {pane} before retrying: {exc}") from exc
    print(f"Fleet opened in {pane}")


def local_state():
    try:
        state = json.loads(STATE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [], []
    lanes = state.get("lanes", [])
    questions = state.get("questions", [])
    prs = state.get("prs", [])
    if not all(isinstance(v, list) for v in (lanes, questions, prs)):
        raise ValueError("Invalid lists")
    if not all(isinstance(s, str) for s in questions + prs):
        raise ValueError("Invalid text")
    for lane in lanes:
        if not all(isinstance(lane[k], str) for k in ("id", "title", "status", "agent")):
            raise ValueError("Invalid lane")
        if lane.get("parent") is not None and not isinstance(lane["parent"], str):
            raise ValueError("Invalid parent")
        lane.setdefault("parent", None)
    return lanes, questions, prs


def agent_data():
    lanes, paths = [], []
    for agent in snapshot()["agents"]:
        name = agent.get("agent") or "terminal"
        key = agent["pane_id"]
        title = agent.get("terminal_title_stripped") or f"{name} · {key}"
        lanes.append(dict(id=key, title=title, agent=name, parent=None,
                          status=agent.get("agent_status") or "unknown"))
        path = agent.get("foreground_cwd") or agent.get("cwd")
        if path:
            paths.append(path)
    return lanes, paths


class Feed:
    """One bounded polling loop per source, so stale I/O never blocks scrolling."""

    def __init__(self):
        self.lock = threading.Lock()
        self.data = {"agents": ([], []), "machine": (None, None),
                     "cron": [], "prs": []}
        self.errors = {}

    def poll(self, key, read, interval):
        while True:
            try:
                value = read()
                error = ""
            except Exception as exc:
                error = str(exc) if isinstance(exc, RuntimeError) else f"{key} unavailable"
                value = {"agents": ([], []), "machine": (None, None)}.get(key, [error])
            with self.lock:
                self.data[key] = value
                self.errors[key] = error
            if not interval:
                return
            time.sleep(interval)

    def machine(self):
        value = metrics.machine()
        lane.record_cpu(value[0])
        return value

    def pull_requests(self):
        with self.lock:
            paths = self.data["agents"][1].copy()
        return metrics.prs(paths or [os.getcwd()])

    def start(self, once=False):
        self.poll("agents", agent_data, 0)
        for key, read, interval in (("agents", agent_data, 1),
                                     ("machine", self.machine, 1),
                                     ("cron", metrics.cron, 30),
                                     ("prs", self.pull_requests, 60)):
            if once:
                if key != "agents":
                    self.poll(key, read, 0)
            else:
                threading.Thread(target=self.poll, args=(key, read, interval),
                                 daemon=True).start()

    def get_data(self):
        with self.lock:
            lanes = {lane["id"]: lane for lane in self.data["agents"][0]}
            cpu, ram = self.data["machine"]
            cron, prs = self.data["cron"], self.data["prs"]
            errors = [self.errors.get(k) for k in ("agents", "machine")]
        try:
            workers, questions, manual = local_state()
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            workers, questions, manual = [], [], []
            errors.append("Cannot read Fleet state")
        for worker in workers:
            lanes.setdefault(worker["id"], worker)
        return dict(lanes=list(lanes.values()), questions=questions,
                    prs=list(dict.fromkeys(manual + prs)), cron=cron,
                    cpu=cpu, ram=ram, error=" · ".join(filter(None, errors)),
                    updated=time.strftime("%H:%M:%S"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--print", action="store_true", help="print a single snapshot")
    mode.add_argument("--open", nargs="?", const="", metavar="PANE_ID",
                      help="split the specified or current pane to the right")
    args = parser.parse_args()
    if args.open is not None:
        try:
            open_panel(args.open or None)
        except (OSError, RuntimeError, KeyError, ValueError, subprocess.TimeoutExpired) as exc:
            parser.error(str(exc))
        return
    feed = Feed()
    feed.start(once=args.print)
    if args.print:
        print("\n".join(panel.render(feed.get_data(), 44)))
    else:
        panel.run(feed.get_data)


if __name__ == "__main__":
    main()
