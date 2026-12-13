"""A verified lane alone must not permit publication."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import ticket


class PublicationGateTests(unittest.TestCase):
    def test_verified_lane_without_review_and_test_evidence_is_rejected(self):
        with TemporaryDirectory() as tmp:
            repo = str(Path(tmp).resolve())
            sha = "a" * 40
            state = dict(ticket="WEB-1", repo=repo, base="b" * 40, profile={},
                         spec="spec", review="review", approved=True)
            state["digest"] = ticket.digest(state)
            (Path(tmp) / "WEB-1.json").write_text(json.dumps(state))
            row = dict(ticket="WEB-1", repo=repo, read_only=True,
                       status="cleaned", verified=True, head=sha)
            with patch.object(ticket, "HOME", Path(tmp)), \
                 patch.object(ticket, "git", return_value=sha), \
                 patch.object(ticket, "lanes", return_value=[row]), \
                 patch.dict("os.environ", {"FLEET_WORKSPACE_HOME": str(Path(tmp) / "workspaces")}):
                # Patch only when the new module exists so this test runs against base too.
                progress = getattr(ticket, "progress", None)
                if progress:
                    with patch.object(progress, "WORKSPACES", Path(tmp) / "workspaces"):
                        with self.assertRaises(ValueError):
                            ticket.execute(SimpleNamespace(action="publication", ticket="WEB-1", confirmed=True, sha=sha))
                else:
                    with self.assertRaises(ValueError):
                        ticket.execute(SimpleNamespace(action="publication", ticket="WEB-1", confirmed=True, sha=sha))
