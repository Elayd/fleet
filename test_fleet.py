"""Run from the fleet directory with python3 -m unittest."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import fleet
import metrics
import panel
import publish


class FleetTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.state = Path(directory) / "state.json"
        for module in (fleet, publish):
            self.enterContext(patch.object(module, "STATE", self.state))
        self.worker = dict(id="ui", title="Sidebar", status="blocked", agent="worker")

    def test_snapshot(self):
        publish.publish("p1", dict(lanes=[self.worker], questions=["Ship today?"], prs=["#1 draft"]))
        agent = dict(agent="codex", pane_id="p1", cwd="/repo", agent_status="working")
        feed = fleet.Feed()
        with (patch.object(fleet, "snapshot", return_value={"agents": [agent]}),
              patch.object(metrics, "machine", return_value=(32, 73)),
              patch.object(metrics, "cron", return_value=["@daily  tidy"]),
              patch.object(metrics, "prs", return_value=["#1 draft", "#2 OPEN"]) as lookup):
            feed.start(once=True)
            lookup.assert_called_once_with(["/repo"])
        data = feed.get_data()
        self.assertEqual(data["prs"], ["#1 draft", "#2 OPEN"])
        view = "\n".join(panel.render(data))
        for label in ["working", "Sidebar", "blocked", "Ship today?", "#1 draft", "#2 OPEN",
                      "32%", "73%", "@daily  tidy", "Orchestrator · working", "[‖ 1 Sidebar]"]:
            self.assertIn(label, view)

    def test_refresh_and_isolation(self):
        for pane in ["p1", "p2"]:
            publish.publish(pane, dict(lanes=[self.worker], questions=[pane]))
        feed = fleet.Feed()
        self.assertEqual(len(feed.get_data()["lanes"]), 2)
        publish.publish("p1", {})
        self.assertEqual(feed.get_data()["questions"], ["p2"])
        self.assertEqual(feed.get_data()["lanes"][0]["id"], "p2/ui")
        self.state.write_text("{")
        self.assertTrue(feed.get_data()["error"])

    def test_cron_hides_arguments(self):
        with patch.object(metrics, "_run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = "TOKEN=secret\n@daily /bin/tool --token secret\n"
            self.assertEqual(metrics.cron(), ["@daily  tool"])

    def test_narrow_diagram(self):
        data = dict(lanes=[dict(self.worker, parent="ui", title="文" * 50)])
        for width in [8, 24, 44]:
            lines = panel.render(data, width)
            self.assertTrue(all(panel._size(line) <= width for line in lines))
            self.assertLess(len(lines), 40)
