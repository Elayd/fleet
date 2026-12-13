#!/usr/bin/env python3
"""Fleet lane manager. Only Git bookkeeping and container control run locally."""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time
import uuid
import resources

HOME = Path(os.environ.get("FLEET_LANE_HOME", "~/.local/state/fleet/lanes")).expanduser().resolve()
LABEL = "dev.fleet.lane"
SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}")
ACTIVE = {"starting", "running", "stopping", "integrating"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def run(*args):
    p = sp.run(args, capture_output=True, text=True)
    require(not p.returncode, p.stderr.strip() or p.stdout.strip() or f"{args[0]} failed")
    return p.stdout.strip()


def git(repo, *args):
    return run("git", "-C", repo, "-c", "core.hooksPath=/dev/null", *args)


def docker(*args):
    return run("docker", *args)


@contextlib.contextmanager
def lock(name="manager"):
    with (HOME / (name + ".lock")).open("a") as f:
        # A concurrent worker may still be executing a long test.
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if name == "manager" else fcntl.LOCK_NB))
        except BlockingIOError:
            raise ValueError("Lane is busy") from None
        yield


def records():
    rows = [json.loads(p.read_text()) for p in HOME.glob("*.json")]
    return sorted(rows, key=lambda r: r["created"])


def load(key):
    require(re.fullmatch("[a-f0-9]{32}", key), "Invalid lane ID")
    return json.loads((HOME / (key + ".json")).read_text())


def save(row, status, **updates):
    row.update(status=status, **updates)
    file = HOME / (row["id"] + ".json")
    tmp = file.with_suffix(".tmp")
    tmp.write_text(json.dumps(row, indent=2))
    tmp.replace(file)


def create(args):
    require(SAFE.fullmatch(args.ticket) and SAFE.fullmatch(args.lane), "Invalid ticket or lane")
    repo = str(Path(args.repo).resolve())
    require(Path(git(repo, "rev-parse", "--show-toplevel")).resolve() == Path(repo),
            "Pass the repository root")
    ticket = args.ticket
    siblings = [x for x in records() if x["ticket"] == ticket and x["repo"] == repo]
    require(not any(x["lane"] == args.lane and x["status"] != "cleaned" for x in siblings),
            "Lane already exists")
    branch = "fleet/" + ticket
    base = args.base or (siblings[0]["base"] if siblings else "HEAD")
    base = git(repo, "rev-parse", "--verify", "--end-of-options", base + "^{commit}")
    require(not siblings or siblings[0]["base"] == base, "Ticket base mismatch")
    approval_fields = {}
    if not args.read_only:
        require(args.approval, "Writable lanes require --approval FILE")
    if args.approval:
        path = Path(args.approval).resolve()
        raw = path.read_bytes()
        approval_fields = {"approval_path": str(path),
                           "approval_sha256": hashlib.sha256(raw).hexdigest()}
        approval = json.loads(raw)
        require(approval.get("approved") is True and approval.get("repo") == repo and
                approval.get("base") == base and approval.get("ticket") == ticket,
                "Approval does not match the repository, ticket and base")
    profile = json.loads(Path(args.profile).read_text()) if args.profile else {}
    require(isinstance(profile, dict) and set(profile) <= {"image","cpus","memory","network"},
            "Invalid profile")
    require(profile.get("network", "bridge") in ("bridge", "none"), "Invalid network")
    require(re.fullmatch(r"[a-zA-Z0-9][\w.:/@-]*", profile.get("image", "fleet-base:local")),
            "Invalid image")
    require(float(profile.get("cpus", 2)) > 0 and
            re.fullmatch(r"[1-9][0-9]*[mgMG]", str(profile.get("memory", "2g"))),
            "Invalid resource limits")
    ref = "refs/heads/" + branch
    if git(repo, "for-each-ref", "--format=%(refname)", ref):
        require(any(x.get("owns_ticket") for x in siblings), "Ticket branch is not Fleet-owned")
        git(repo, "merge-base", "--is-ancestor", base, ref)
    elif not args.read_only:
        git(repo, "update-ref", ref, base, "0" * len(base))
    key = uuid.uuid4().hex
    row = dict(id=key, ticket=ticket, repo=repo, base=base, lane=args.lane, **approval_fields,
               created=time.time_ns(), ticket_branch=branch, read_only=args.read_only,
               owns_ticket=not args.read_only, profile=profile,
               branch=None if args.read_only else "fleet-lane/" + key,
               path=str(HOME / "trees" / key), container="fleet-" + key)
    save(row, "queued")
    return row


def owned(row):
    """Check both name and ownership marker, including stopped containers."""
    found = docker("ps", "-aq", "--no-trunc", "--filter", f"name=^/{row['container']}$")
    if not found:
        return None
    label = docker("inspect", "-f", '{{index .Config.Labels "' + LABEL + '"}}', found)
    require(label == row["id"], "Container ownership mismatch")
    return found


def stop(row, status, **updates):
    save(row, "stopping")
    cid = owned(row)
    if cid:
        docker("stop", "-t", "2", cid)
    save(row, status, **updates)


def checked_tree(row):
    tree = Path(row["path"])
    require(tree == HOME / "trees" / row["id"] and not tree.is_symlink(),
            "Worktree ownership mismatch")
    marker = tree / ".git"
    require(not marker.is_symlink() and marker.read_text() == row["marker"],
            "Worktree metadata changed")
    require(git(tree, "branch", "--show-current") == (row["branch"] or ""),
            "Unexpected worktree branch")
    return tree


def validate_approval(row):
    if row["read_only"] and not row.get("approval_path"):
        return
    original = Path(row["approval_path"]).read_bytes()
    require(hashlib.sha256(original).hexdigest() == row["approval_sha256"],
            "Approval changed. Restore the original reviewed approval before retrying.")
    git(row["repo"], "merge-base", "--is-ancestor", row["base"], "refs/heads/" + row["ticket_branch"])
    if "head" in row:
        git(row["repo"], "merge-base", "--is-ancestor", row["base"], row["head"])


def launch(row):
    validate_approval(row)
    save(row, "starting")
    path = row["path"]
    repo = row["repo"]
    if "marker" not in row:
        ref = "refs/heads/" + row["ticket_branch"]
        head = git(repo, "rev-parse", ref) if git(repo, "for-each-ref", "--format=%(refname)", ref) else row["base"]
        options = ["--detach"] if row["read_only"] else ["-b", row["branch"]]
        git(repo, "worktree", "add", *options, path, head)
        save(row, "starting", head=head, marker=(Path(path) / ".git").read_text())
    checked_tree(row)
    cid = owned(row)
    if cid:
        docker("start", cid)
    else:
        p = row["profile"]
        mount = "type=bind,src=" + path + ",dst=/workspace" + (",readonly" if row["read_only"] else "")
        docker("run", "-d", "--name", row["container"], "--label", LABEL + "=" + row["id"],
               "--cpus", str(p.get("cpus", 2)), "--memory", str(p.get("memory", "2g")),
               "--network", p.get("network", "bridge"), "--cap-drop=ALL",
               "--security-opt=no-new-privileges", "--mount", mount, "-w", "/workspace",
               "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
               "--entrypoint", "sleep", p.get("image", "fleet-base:local"), "infinity")
    require(docker("inspect", "-f", "{{.State.Running}}", row["container"]) == "true",
            "The lane entrypoint exited")
    save(row, "running", error=None)


def available(rows):
    # A worker process holds one slot lock until its helper container exits.
    limit = int(os.environ.get("FLEET_SLOTS", 3))
    require(limit > 0, "Invalid FLEET_SLOTS")
    slots = limit - sum(x["status"] in ACTIVE for x in rows)
    for path in HOME.glob("*.slot"):
        with path.open("a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                slots -= 1
            else:
                path.unlink()
    return slots


@contextlib.contextmanager
def external_slot():
    """Share the lane budget with a host-managed docker run --rm job."""
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = HOME / (uuid.uuid4().hex + ".slot")
    while True:
        with lock():
            if not admission(records(), {"profile": {"memory": os.environ.get("FLEET_EVIDENCE_MEMORY", "2g")}}):
                held = path.open("x")
                held.write(str(resources.memory_bytes(os.environ.get("FLEET_EVIDENCE_MEMORY", "2g"))))
                held.flush()
                fcntl.flock(held, fcntl.LOCK_EX)
                break
        time.sleep(1)
    try:
        yield
    finally:
        with lock():
            held.close()
            path.unlink(missing_ok=True)
            schedule()


def slot_memory():
    total = 0
    for path in HOME.glob("*.slot"):
        try:
            total += int(path.read_text() or 0)
        except (OSError, ValueError):
            total += resources.memory_bytes("2g")
    return total


def admission(rows, row):
    snapshot = resources.measure(rows)
    duration = resources.cpu_duration(HOME / "cpu-pressure.state", snapshot["cpu"])
    reasons = resources.reasons(rows, row, duration, snapshot, slot_memory())
    if available(rows) <= 0:
        reasons.insert(0, "worker slots full")
    return reasons


def record_cpu(cpu):
    if cpu is None:
        return
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock():
        resources.cpu_duration(HOME / "cpu-pressure.state", cpu)


def monitor():
    while True:
        with lock():
            schedule()
            if not any(r["status"] == "queued" for r in records()):
                return
        time.sleep(1)


def ensure_monitor():
    if any(r["status"] == "queued" for r in records()):
        sp.Popen([sys.executable, str(Path(__file__).resolve()), "_monitor"],
                 stdin=sp.DEVNULL, stdout=sp.DEVNULL, stderr=sp.DEVNULL,
                 start_new_session=True, close_fds=True)


def reconcile():
    for row in records():
        if row["status"] in {"starting", "stopping", "running", "integrating"}:
            try:
                cid = owned(row)
                state = docker("inspect", "-f", "{{.State.Running}}", cid) if cid else "false"
                require(state in ("true", "false"), "Unknown container state")
                running = state == "true"
            except (ValueError, OSError):
                # Docker or ownership is uncertain: retain the reservation.
                continue
            if row["status"] == "starting" and running:
                save(row, "running", error=None)
            elif row["status"] == "stopping" and running:
                # Keep the reservation until an explicit retry can stop it.
                continue
            elif row["status"] == "integrating" and running:
                continue
            elif row["status"] != "running" or not running:
                save(row, "failed", error="Interrupted or stopped container; retained for inspection")
        elif row["status"] == "cleaning":
            try:
                cleanup(row)
            except (ValueError, OSError, KeyError) as exc:
                save(row, "cleaning", error=str(exc))


def schedule():
    reconcile()
    rows = records()
    for row in rows:
        if row["status"] != "queued":
            continue
        reasons = admission(rows, row)
        if reasons:
            save(row, "queued", queue_reasons=reasons)
            continue
        try:
            launch(row)
            row["status"] = "running"
        except (ValueError, OSError) as exc:
            try:
                stop(row, "failed", error=str(exc))
            except (ValueError, OSError):
                save(row, "stopping", error=str(exc))
                break



def integrate(row):
    require(not row["read_only"], "Cannot integrate read-only lane")
    validate_approval(row)
    stop(row, "integrating")
    repo = row["repo"]
    tree = checked_tree(row)
    git(tree, "add", "-A")
    if git(tree, "diff", "--cached", "--name-only"):
        git(tree, "commit", "-m", row["ticket"] + " " + row["lane"])
    commit = git(tree, "rev-parse", "HEAD")
    ref = "refs/heads/" + row["ticket_branch"]
    require("branch " + ref not in git(repo, "worktree", "list", "--porcelain").splitlines(),
            "Ticket branch is checked out")
    old = git(repo, "rev-parse", ref)
    git(repo, "merge-base", "--is-ancestor", row["base"], old)
    common = git(repo, "merge-base", old, commit)
    if common == old:
        new = commit
    elif common == commit:
        new = old
    else:
        tree_id = git(repo, "merge-tree", "--write-tree", old, commit)
        new = git(repo, "commit-tree", tree_id, "-p", old, "-p", commit,
                  "-m", "Integrate " + row["lane"])
    git(repo, "update-ref", ref, new, old)
    save(row, "integrated", commit=commit, result=new)


def cleanup(row):
    require(row["status"] in ("cleaning", "cleaned"), "Cleanup requires successful verification")
    if row["status"] == "cleaned":
        return
    repo = row["repo"]
    if row.get("verified"):
        import progress
        head = git(repo, "rev-parse", "refs/heads/" + row["ticket_branch"])
        require(head == row.get("verified_head"), "Ticket head changed since verification")
        approval = json.loads(Path(row["approval_path"]).read_text())
        validate_approval(row)
        progress.require_complete(approval, head)
    if row["branch"]:
        git(repo, "merge-base", "--is-ancestor", row["commit"], "refs/heads/" + row["ticket_branch"])
    cid = owned(row)
    if cid:
        docker("rm", "-f", "-v", cid)
    if Path(row["path"]).exists():
        tree = checked_tree(row)
        if git(tree, "status", "--porcelain", "--ignored"):
            error = f"Dirty or ignored files retained at {tree}. Inspect them before cleanup {row['id']}."
            save(row, "cleaning", error=error)
            raise ValueError(error)
        git(repo, "worktree", "remove", row["path"])
    if row["branch"]:
        ref = "refs/heads/" + row["branch"]
        if git(repo, "for-each-ref", "--format=%(refname)", ref):
            git(repo, "update-ref", "-d", ref, row["commit"])
    save(row, "cleaned", error=None)


def finish(row, verify):
    require(row["read_only"], "Expected read-only lane")
    targets = [row]
    if verify:
        require(row.get("approval_path"), "Verification requires --approval FILE")
        validate_approval(row)
        repo = row["repo"]
        tree = checked_tree(row)
        require(not git(tree, "status", "--porcelain", "--ignored") and
                git(tree, "rev-parse", "HEAD") == row["head"], "Verification tree was changed")
        require(git(repo, "rev-parse", "refs/heads/" + row["ticket_branch"]) == row["head"],
                "Ticket changed since verification started")
        import progress
        approval = json.loads(Path(row["approval_path"]).read_text())
        progress.require_complete(approval, row["head"])
        targets += [r for r in records() if r["repo"] == repo and r["ticket"] == row["ticket"]
                    and r["status"] == "integrated"]
    stop(row, "cleaning")
    for item in targets:
        save(item, "cleaning", verified=verify, verified_head=row.get("head") if verify else None, approval_path=row.get("approval_path"), approval_sha256=row.get("approval_sha256"))
    for item in targets:
        cleanup(item)


def execute(row, cmd):
    require(cmd, "Command required")
    cid = owned(row)
    require(cid, "Missing container")
    with (HOME / (row["id"] + ".log")).open("ab") as log:
        with sp.Popen(["docker", "exec", "-i", cid, *cmd], stdout=sp.PIPE, stderr=sp.STDOUT) as p:
            for chunk in iter(lambda: p.stdout.read1(65536), b""):
                log.write(chunk)
                sys.stdout.buffer.write(chunk)
                sys.stdout.buffer.flush()
        require(p.returncode == 0, f"Container command failed ({p.returncode})")


def handle(args):
    if args.action == "status":
        rows = [load(args.id)] if args.id else records()
        for row in rows:
            row["retained_bytes"] = resources.retained_usage({
                "worktree": row["path"], "logs": HOME / (row["id"] + ".log"),
                "evidence": Path.home() / "Documents" / "Fleet" / Path(row["repo"]).name / row["ticket"] / "evidence",
                "caches": HOME / "caches" / row["id"]})
        return rows[0] if args.id else rows
    if args.action == "start":
        with lock():
            docker("info", "--format", "{{.ServerVersion}}")
            require(int(os.environ.get("FLEET_SLOTS", 3)) > 0, "Invalid FLEET_SLOTS")
            row = create(args)
            reconcile()
            schedule()
            ensure_monitor()
            return load(row["id"])
    with lock(args.id):
        row = load(args.id)
        op = args.action
        if op in ("exec", "verify", "integrate", "finish"):
            require(row["status"] == "running", "Lane must be running")
            if op in ("verify", "finish"):
                require(row["read_only"], "A read-only lane is required")
        try:
            if op in ("exec", "verify"):
                execute(row, args.command)
                if op == "exec":
                    return None
            with lock():
                # schedule() may have promoted a queued lane while this call waited.
                row = load(args.id)
                if op == "retry":
                    require(row["status"] in ("failed", "stopped"), "Lane is not stopped")
                    save(row, "queued")
                elif op == "stop":
                    require(row["status"] in ACTIVE | {"queued"}, "Cannot stop this lane")
                    stop(row, "stopped")
                elif op == "integrate":
                    integrate(row)
                elif op in ("finish", "verify"):
                    finish(row, op == "verify")
                elif op == "cleanup":
                    cleanup(row)
                schedule()
                ensure_monitor()
                return load(row["id"])
        except (ValueError, OSError, KeyboardInterrupt) as exc:
            if row["status"] == "cleaning":
                with lock():
                    schedule()
            if op in ("exec", "verify", "integrate", "finish") and row["status"] in ("running", "integrating"):
                with lock():
                    stop(row, "failed", error=str(exc))
                    schedule()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("_monitor")
    start = sub.add_parser("start")
    for name in ("repo", "ticket", "lane"):
        start.add_argument(name)
    for option in ("base", "profile", "approval"):
        start.add_argument("--" + option)
    start.add_argument("--read-only", action="store_true")
    sub.add_parser("status").add_argument("id", nargs="?")
    for op in ("exec", "verify", "stop", "retry", "integrate", "finish", "cleanup"):
        command = sub.add_parser(op)
        command.add_argument("id")
        if op in ("exec", "verify"):
            command.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if getattr(args, "id", None):
        require(re.fullmatch("[a-f0-9]{32}", args.id), "Invalid lane ID")
    os.umask(0o077)
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    if args.action == "_monitor":
        monitor()
        return 0
    result = handle(args)
    if result is not None:
        print(json.dumps(result))
        if isinstance(result, dict) and result["status"] in ("failed", "stopping") and args.action != "status":
            return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError) as err:
        sys.exit(str(err))
