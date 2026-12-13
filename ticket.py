#!/usr/bin/env python3
"""Fleet control plane. Record picker decisions, launch lanes and check delivery."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import progress

HOME = Path(os.environ.get("FLEET_TICKET_HOME", "~/.local/state/fleet/tickets")).expanduser().resolve()
LANE = Path(__file__).resolve().with_name("lane.py")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*cmd):
    return subprocess.check_output(cmd, text=True, stdin=subprocess.DEVNULL).strip()


def git(repo, *args):
    return run("git", "-C", repo, "-c", "core.hooksPath=/dev/null", *args)


def lanes(*args):
    return json.loads(run(sys.executable, LANE, *args))


def save(path, state):
    with tempfile.NamedTemporaryFile("w", dir=HOME, delete=False) as out:
        json.dump(state, out, indent=2)
    os.replace(out.name, path)


def digest(record):
    fields = {k: record[k] for k in ("ticket", "repo", "base", "profile", "spec", "review")}
    return hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()


def read_input():
    text = sys.stdin.read().strip()
    require(text, "Provide text on stdin")
    return text


def execute(args):
    key = args.ticket
    require(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", key), "Invalid ticket")
    path = HOME / (key + ".json")
    state = json.loads(path.read_text()) if path.exists() else {}
    action = args.action
    if state:
        require(state["ticket"] == key, "Use the existing ticket's exact spelling")
    if action == "draft":
        repo = str(Path(args.repo).expanduser().resolve())
        require(Path(git(repo, "rev-parse", "--show-toplevel")).resolve() == Path(repo),
                "Provide the repository root")
        base = git(repo, "rev-parse", "--verify", "--end-of-options", args.base + "^{commit}")
        require(not state or (repo == state["repo"] and base == state["base"]),
                "Ticket is already bound to another repository or base")
        require(not state.get("approved"), "Ticket already approved. Use a new key for new scope.")
        profile = json.loads(Path(args.profile).read_text()) if args.profile else {}
        require(isinstance(profile, dict) and set(profile) <= {"image","cpus","memory","network"},
                "Invalid profile")
        progress.init(repo, key)
        state = dict(ticket=key, repo=repo, base=base, profile=profile, spec=read_input(),
                     review="", approved=False)
    else:
        require(state, "Draft this ticket first")
        if action == "show":
            return state
        if action == "review":
            require(not state["approved"], "Already approved")
            state["review"] = read_input()
            state["digest"] = digest(state)
        elif action == "approve":
            require(state["review"] and args.digest == digest(state) == state.get("digest"),
                    "Review the current specification and confirm its exact digest")
            state["approved"] = True
        elif action == "start":
            require(args.read_only or (state["approved"] and state["digest"] == digest(state)),
                    "Writable work requires approval of this reviewed specification")
            mode = ["--read-only"] if args.read_only else []
            if state.get("approved"):
                mode.extend(["--approval", str(path)])
            if state["profile"]:
                profile = HOME / (key + ".profile")
                save(profile, state["profile"])
                mode.extend(["--profile", str(profile)])
            return lanes("start", state["repo"], key, args.lane, "--base", state["base"], *mode)
        elif action == "publication":
            require(state["approved"] and args.confirmed, "Ask before publishing")
            head = git(state["repo"], "rev-parse", "refs/heads/fleet/" + key)
            require(args.sha == head, "Confirm the current ticket head")
            rows = [r for r in lanes("status")
                    if r["repo"] == state["repo"] and r["ticket"] == key]
            require(rows and all(r["status"] == "cleaned" for r in rows),
                    "Resolve unfinished lanes first")
            require(any(r["read_only"] and r.get("verified") and r.get("head") == head
                        for r in rows), "Verify this exact ticket head first")
            progress.require_complete(state, head)
            state["publication_approved_sha"] = head
    if action in ("draft", "review", "approve"):
        progress.approval_artifacts(state)
    save(path, state)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("draft","show","review","approve","start","publication"):
        command = sub.add_parser(name)
        command.add_argument("ticket")
        if name == "draft":
            command.add_argument("repo")
            command.add_argument("--base", required=True)
            command.add_argument("--profile", help="JSON file scoped to this repository")
        elif name == "approve":
            command.add_argument("digest")
        elif name == "start":
            command.add_argument("lane")
            command.add_argument("--read-only", action="store_true")
        elif name == "publication":
            command.add_argument("sha")
            command.add_argument("--confirmed", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (HOME / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        print(json.dumps(execute(args), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as err:
        sys.exit(str(err))
