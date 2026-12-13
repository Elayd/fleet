import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import ticket


class TicketTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(ticket, "HOME", self.home))
        self.enterContext(patch.object(ticket.progress, "WORKSPACES", self.home / "workspaces"))
        self.git = self.enterContext(patch.object(ticket, "git"))
        self.git.side_effect = lambda repo, *args: repo if "--show-toplevel" in args else "a"*40
        self.lanes = self.enterContext(patch.object(ticket, "lanes"))
        self.call("draft", "first", repo=self.home, base="main", profile=None)

    def call(self, action, text="", **kwargs):
        with patch("sys.stdin", io.StringIO(text)):
            return ticket.execute(SimpleNamespace(action=action, ticket="WEB-1", **kwargs))

    def test_digest(self):
        with self.assertRaises(ValueError):
            self.call("start", lane="test", read_only=False)
        self.call("start", lane="research", read_only=True)
        self.assertIn("--read-only", self.lanes.call_args.args)
        old = self.call("review", "revise")
        self.call("draft", "edited", repo=self.home, base="main", profile=None)
        reviewed = self.call("review", "ready")
        with self.assertRaises(ValueError):
            self.call("approve", digest=old["digest"])
        self.call("approve", digest=reviewed["digest"])
        self.call("start", lane="test", read_only=False)
        self.assertIn("--approval", self.lanes.call_args.args)

    def test_publication(self):
        self.call("approve", digest=self.call("review", "ready")["digest"])
        sha = "a"*40
        self.lanes.return_value = []
        with self.assertRaises(ValueError):
            self.call("publication", confirmed=True, sha=sha)
        self.lanes.return_value = [dict(ticket="WEB-1", repo=str(self.home.resolve()),
                                         read_only=True, status="cleaned", verified=True, head=sha)]
        for decision, ref in [(False, sha), (True, "b"*40)]:
            with self.assertRaises(ValueError):
                self.call("publication", confirmed=decision, sha=ref)
        with self.assertRaises(ValueError):
            self.call("publication", confirmed=True, sha=sha)
        with patch.object(ticket.progress, "require_complete") as gate:
            self.assertEqual(self.call("publication", confirmed=True, sha=sha)["publication_approved_sha"], sha)
            gate.assert_called_once()
