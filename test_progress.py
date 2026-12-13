import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import progress


def add_task(root, repo, n):
    progress.WORKSPACES = Path(root)
    progress.update_task(repo, "T-1", "task-%s" % n, True, "evidence/log")


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.tmp)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.enterContext(patch.object(progress, "WORKSPACES", self.root / "workspaces"))
        self.state = {"repo": str(self.repo), "ticket": "T-1"}
        progress.init(self.repo, "T-1")
        self.head = "a" * 40

    def test_concurrent_checklist_updates(self):
        children = [multiprocessing.Process(target=add_task, args=(str(progress.WORKSPACES), self.repo, n)) for n in range(12)]
        for child in children: child.start()
        for child in children:
            child.join()
            self.assertEqual(child.exitcode, 0)
        tasks = (progress.workspace(self.repo, "T-1") / "tasks.md").read_text()
        for n in range(12): self.assertIn("[x] task-%s " % n, tasks)

    def test_exact_head_evidence(self):
        root = progress.workspace(self.repo, "T-1")
        for name in ("tests.log", "red.log", "green.log", "review.md"):
            (root / name).write_text(name)
        with self.assertRaises(ValueError): progress.require_complete(self.state, self.head)
        progress.record(self.repo, "T-1", self.head, "tests", ["tests.log"])
        progress.record(self.repo, "T-1", self.head, "tdd", ["red.log", "green.log"], command="python -m unittest test_x", starting="b" * 40, independent=True)
        progress.record(self.repo, "T-1", self.head, "review", ["review.md"], independent=True)
        progress.configure(self.repo, "T-1", ui=False, tdd=True)
        progress.require_complete(self.state, self.head)
        with self.assertRaises(ValueError): progress.require_complete(self.state, "c" * 40)
        (root / "tests.log").write_text("changed")
        with self.assertRaises(ValueError): progress.require_complete(self.state, self.head)

    def test_completion_and_live_stage(self):
        with patch.object(progress.publish, "publish") as published:
            progress.stage(self.repo, "T-1", "queued", "Waiting for memory")
            row = published.call_args.args[1]["lanes"][0]
            self.assertEqual((row["stage"], row["reason"]), ("queued", "Waiting for memory"))
            with self.assertRaises(ValueError): progress.stage(self.repo, "T-1", "blocked")
            with patch.object(progress.subprocess, "check_output", return_value=self.head):
                with self.assertRaises(ValueError): progress.stage(self.repo, "T-1", "complete", head=self.head)

    def test_approval_is_immutable(self):
        state = dict(self.state, base="b" * 40, profile={}, spec="approved", review="ready", digest="one", approved=True)
        progress.approval_artifacts(state)
        state.update(spec="changed", digest="two")
        with self.assertRaises(ValueError): progress.approval_artifacts(state)
        self.assertIn("approved", (progress.workspace(self.repo, "T-1") / "approval.json").read_text())

    def test_explicit_decisions_and_ui_evidence(self):
        root = progress.workspace(self.repo, "T-1")
        for name in ("tests", "review", "exception", "before", "after", "comparison", "video", "steps"):
            (root / name).write_text(name)
        progress.configure(self.repo, "T-1", ui=True, tdd=True)
        progress.record(self.repo, "T-1", self.head, "tests", ["tests"])
        progress.record(self.repo, "T-1", self.head, "review", ["review"], independent=True)
        progress.record(self.repo, "T-1", self.head, "tdd-exception", ["exception"], approved=True)
        with self.assertRaises(ValueError): progress.require_complete(self.state, self.head)
        progress.record(self.repo, "T-1", self.head, "ui", ["before", "after", "comparison", "video", "steps"])
        progress.require_complete(self.state, self.head)
