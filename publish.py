"""Publish one Herdr pane's Fleet snapshot from stdin, preserving other panes."""
import argparse
import fcntl
from graphlib import CycleError, TopologicalSorter
import json
import os
from pathlib import Path
import sys
import tempfile

STATE = Path.home() / ".local/state/fleet/state.json"
KEYS = ("lanes", "questions", "prs")


def label(value):
    if not isinstance(value, str) or not value.strip() or not value.isprintable():
        raise ValueError("Expected a non-empty, printable label")
    return value.strip()


def snapshot(pane, data):
    if not isinstance(data, dict) or any(not isinstance(data.get(k, []), list) for k in KEYS):
        raise ValueError("Expected an object with lanes, questions and prs lists")
    lanes = []
    graph = {}
    for row in data.get("lanes", []):
        if not isinstance(row, dict):
            raise ValueError("Invalid lane")
        lane = {k: label(row.get(k)) for k in ("id", "title", "status", "agent")}
        lane.update(id=f'{pane}/{lane["id"]}', parent=pane)
        for field in ("stage", "reason"):
            if row.get(field): lane[field] = label(row[field])
        if lane["id"] in graph:
            raise ValueError("Duplicate lane ID")
        if "depends_on" in row:
            if not isinstance(row["depends_on"], list):
                raise ValueError("depends_on must be a list of sibling task IDs")
            lane["depends_on"] = list(dict.fromkeys(
                f"{pane}/{label(dep)}" for dep in row["depends_on"]))
        graph[lane["id"]] = lane.get("depends_on", [])
        lanes.append(lane)
    if any(dep not in graph for deps in graph.values() for dep in deps):
        raise ValueError("Each dependency must name a task in this snapshot")
    try:
        TopologicalSorter(graph).prepare()
    except CycleError as exc:
        raise ValueError("Circular task dependency") from exc
    return dict(lanes=lanes, questions=list(map(label, data.get("questions", []))),
                prs=list(map(label, data.get("prs", []))))


def publish(pane, data):
    update = snapshot(pane, data)
    directory = STATE.parent
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / "state.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(STATE.read_text()) if STATE.exists() else {}
        panes = state.get("_panes")
        if panes is None:
            panes = {}
            if any(state.get(k) for k in KEYS):
                panes["_existing"] = {k: state.get(k, []) for k in KEYS}
        if any(update.values()):
            panes[pane] = update
        else:
            panes.pop(pane, None)
        state["_panes"] = panes
        for key in KEYS:
            state[key] = [row for group in panes.values() for row in group[key]]
        with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as out:
            try:
                json.dump(state, out)
                out.close()
                os.replace(out.name, STATE)
            finally:
                Path(out.name).unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pane_id")
    args = parser.parse_args()
    try:
        publish(label(args.pane_id), json.load(sys.stdin))
    except (ValueError, OSError, TypeError, KeyError) as error:
        parser.error(str(error))
