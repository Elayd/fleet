#!/usr/bin/env python3
"""Concurrent ticket progress and exact-commit delivery evidence."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import quote

import publish

WORKSPACES = Path(os.environ.get("FLEET_WORKSPACE_HOME", "~/Documents/Fleet")).expanduser()
STAGES = ("planning", "queued", "implementation", "verification", "review", "fixing", "complete", "blocked")


def workspace(repo, ticket):
    repo = Path(repo).expanduser().resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", ticket):
        raise ValueError("Invalid ticket")
    if not repo.name or repo.name in (".", ".."):
        raise ValueError("Invalid repository")
    return WORKSPACES / repo.name / ticket


def atomic(path, content):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as out:
        try:
            out.write(content)
            out.flush()
            os.fsync(out.fileno())
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)


@contextmanager
def locked(repo, ticket):
    root = workspace(repo, ticket)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / ".progress.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        identity = root / ".repo"
        name = str(Path(repo).expanduser().resolve())
        if identity.exists() and identity.read_text() != name:
            raise ValueError("Workspace belongs to a different repository")
        if not identity.exists(): atomic(identity, name)
        yield root


def init(repo, ticket):
    with locked(repo, ticket) as root:
        if not (root / "progress.json").exists():
            atomic(root / "progress.json", json.dumps({"stage": "planning", "reason": "", "evidence": {}}, indent=2))
        return root


def load(root):
    path = root / "progress.json"
    return json.loads(path.read_text()) if path.exists() else {"stage": "planning", "reason": "", "evidence": {}}


def write(root, state):
    atomic(root / "progress.json", json.dumps(state, indent=2) + "\n")


def approval_artifacts(state):
    with locked(state["repo"], state["ticket"]) as root:
        sealed = root / "approval.json"
        if sealed.exists():
            previous = json.loads(sealed.read_text())
            if previous.get("digest") != state.get("digest"):
                raise ValueError("Workspace approval is immutable")
            return
        atomic(root / "spec.md", state["spec"] + "\n")
        atomic(root / "review.md", state.get("review", "") + "\n")
        if state.get("approved"):
            atomic(sealed, json.dumps({k: state[k] for k in ("ticket", "repo", "base", "profile", "spec", "review", "digest")}, indent=2) + "\n")


def configure(repo, ticket, *, ui, tdd):
    if not isinstance(ui, bool) or not isinstance(tdd, bool): raise ValueError("Explicit UI and TDD decisions are required")
    with locked(repo, ticket) as root:
        state = load(root)
        state.update(ui=ui, tdd=tdd)
        write(root, state)


def current_head(repo, ticket):
    return subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--verify", "refs/heads/fleet/" + ticket], text=True).strip()


def stage(repo, ticket, name, reason="", head=None):
    if name not in STAGES or (name in ("queued", "blocked") and not reason.strip()):
        raise ValueError("Invalid stage or missing reason")
    with locked(repo, ticket) as root:
        state = load(root)
        if name == "complete":
            if not head or head != current_head(repo, ticket): raise ValueError("Completion requires current ticket head")
            check_complete(root, state, head)
            if head != current_head(repo, ticket): raise ValueError("Ticket head changed")
        state.update(stage=name, reason=reason.strip(), completed_head=head if name == "complete" else None)
        write(root, state)
    pane = "ticket-" + hashlib.sha256((str(Path(repo).resolve()) + "\0" + ticket).encode()).hexdigest()[:16]
    status = {"queued": "queued", "blocked": "blocked", "complete": "done"}.get(name, "running")
    publish.publish(pane, {"lanes": [{"id": ticket, "title": ticket, "agent": "orchestrator", "status": status, "stage": name, "reason": reason.strip()}]})


def update_task(repo, ticket, task, done, link, head=None):
    if not re.fullmatch(r"T[0-9]+", task) or not link or any(c in link for c in "\r\n()"):
        raise ValueError("Invalid task ID or evidence link")
    with locked(repo, ticket) as root:
        paths = list((root / "specs").glob("[0-9][0-9][0-9]-*/tasks.md"))
        if len(paths) != 1: raise ValueError("Expected exactly one active Spec Kit checklist")
        path = paths[0]
        if not path.resolve().is_relative_to(root.resolve()): raise ValueError("Invalid checklist path")
        lines = path.read_text().splitlines(keepends=True)
        pattern = re.compile(r"^(\s*- \[[ xX]\] )" + re.escape(task) + r"(?=\s|$)")
        matches = [i for i, line in enumerate(lines) if pattern.match(line)]
        if len(matches) != 1: raise ValueError("Expected exactly one matching task ID")
        if done:
            if not head or head != current_head(repo, ticket): raise ValueError("Task completion requires current ticket head")
            check_complete(root, load(root), head)
            file_record(root, link)
        i = matches[0]
        lines[i] = re.sub(r"^(\s*- \[)[ xX](\])", lambda m: m.group(1) + ("x" if done else " ") + m.group(2), lines[i], count=1)
        target = (root / link).resolve()
        relative = os.path.relpath(target, path.parent.resolve())
        evidence = "[evidence](%s)" % quote(relative, safe="/.-_~")
        if evidence not in lines[i]:
            ending = "\n" if lines[i].endswith("\n") else ""
            lines[i] = lines[i].rstrip("\n") + " " + evidence + ending
        if done and head != current_head(repo, ticket): raise ValueError("Ticket head changed")
        atomic(path, "".join(lines))


def file_record(root, name):
    path = (root / name).resolve()
    if not path.is_relative_to(root.resolve()) or not path.is_file(): raise ValueError("Evidence must be an existing workspace file")
    return {"path": str(path.relative_to(root.resolve())), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def record(repo, ticket, head, kind, paths, **metadata):
    if not re.fullmatch(r"[0-9a-f]{40,64}", head): raise ValueError("Expected full commit hash")
    counts = {"tests": 1, "tdd": 2, "tdd-exception": 1, "review": 1, "ui": 5}
    if kind not in counts or len(paths) != counts[kind]: raise ValueError("Invalid evidence kind or file count")
    if kind in ("tests", "review") and metadata.get("verdict") != {"tests": "pass", "review": "ready"}[kind]: raise ValueError("Explicit passing verdict required")
    if kind == "review" and metadata.get("independent") is not True: raise ValueError("Review must be independent")
    if kind == "tdd-exception" and metadata.get("approved") is not True: raise ValueError("Replay exception requires approval")
    if kind == "tdd" and (metadata.get("independent") is not True or not metadata.get("command") or not re.fullmatch(r"[0-9a-f]{40,64}", metadata.get("starting", ""))):
        raise ValueError("Replay requires an independent verifier, command and starting commit")
    with locked(repo, ticket) as root:
        files = [file_record(root, p) for p in paths]
        validate_artifacts(root, kind, files)
        state = load(root)
        state.setdefault("evidence", {}).setdefault(head, {})[kind] = {"files": files, **metadata}
        write(root, state)


def validate_artifacts(root, kind, files):
    for item in files:
        data = (root / item["path"]).read_bytes()
        if not data.strip(): raise ValueError("Empty evidence: " + item["path"])
        if kind in ("tests", "review"):
            text = data.decode("utf-8", errors="replace")
            negative = r"\b(?:FAILED|FAILURE|FAIL|REVISE)\b"
            if re.search(negative, text, re.IGNORECASE): raise ValueError("Evidence contains a negative verdict")


def check_complete(root, state, head):
    if not isinstance(state.get("ui"), bool) or not isinstance(state.get("tdd"), bool):
        raise ValueError("Record explicit UI and TDD decisions")
    records = state.get("evidence", {}).get(head, {})
    required = ["tests", "review"]
    if state["tdd"]: required.append("tdd" if "tdd" in records else "tdd-exception")
    if state["ui"]: required.append("ui")
    for kind in required:
        record_ = records.get(kind)
        if not record_: raise ValueError("Missing %s evidence for %s" % (kind, head))
        if kind in ("tests", "review") and record_.get("verdict") != {"tests": "pass", "review": "ready"}[kind]: raise ValueError("Explicit passing verdict required")
        if kind == "review" and record_.get("independent") is not True: raise ValueError("Review must be independent")
        if kind == "tdd-exception" and record_.get("approved") is not True: raise ValueError("Replay exception requires approval")
        if kind == "tdd" and (record_.get("independent") is not True or not record_.get("command") or not re.fullmatch(r"[0-9a-f]{40,64}", record_.get("starting", ""))): raise ValueError("Invalid independent replay")
        for item in record_["files"]:
            if file_record(root, item["path"]) != item: raise ValueError("Evidence changed: " + item["path"])
        validate_artifacts(root, kind, record_["files"])
    return True


def require_complete(ticket_state, head):
    with locked(ticket_state["repo"], ticket_state["ticket"]) as root:
        return check_complete(root, load(root), head)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "configure", "stage", "task", "evidence", "check"):
        p = subs.add_parser(name); p.add_argument("repo"); p.add_argument("ticket")
        if name == "configure":
            p.add_argument("--ui", choices=("yes", "no"), required=True); p.add_argument("--tdd", choices=("yes", "no"), required=True)
        elif name == "stage": p.add_argument("stage", choices=STAGES); p.add_argument("--reason", default=""); p.add_argument("--head")
        elif name == "task":
            p.add_argument("task"); p.add_argument("--status", choices=("open", "done"), required=True); p.add_argument("--link", required=True); p.add_argument("--head")
        elif name == "evidence":
            p.add_argument("head"); p.add_argument("kind", choices=("tests", "tdd", "tdd-exception", "review", "ui")); p.add_argument("paths", nargs="+")
            p.add_argument("--verdict", choices=("pass", "ready")); p.add_argument("--command"); p.add_argument("--starting"); p.add_argument("--independent", action="store_true"); p.add_argument("--approved", action="store_true")
        elif name == "check": p.add_argument("head")
    a = parser.parse_args()
    if a.action == "init": print(init(a.repo, a.ticket))
    elif a.action == "configure": configure(a.repo, a.ticket, ui=a.ui == "yes", tdd=a.tdd == "yes")
    elif a.action == "stage": stage(a.repo, a.ticket, a.stage, a.reason, a.head)
    elif a.action == "task": update_task(a.repo, a.ticket, a.task, a.status == "done", a.link, head=a.head)
    elif a.action == "evidence": record(a.repo, a.ticket, a.head, a.kind, a.paths, command=a.command, starting=a.starting, independent=a.independent, approved=a.approved, verdict=a.verdict)
    else: require_complete({"repo": a.repo, "ticket": a.ticket}, a.head)


if __name__ == "__main__": main()
