"""Replay against FLEET_TEST_LANE=/tmp/base_lane.py and final lane.py."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import resources

spec = importlib.util.spec_from_file_location("replay_lane", os.environ.get("FLEET_TEST_LANE", "lane.py"))
lane = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lane)

class AdmissionReplay(unittest.TestCase):
    def test_disk_pressure_queues_instead_of_launching(self):
        row = {"id": "c" * 32, "created": 1, "status": "queued", "profile": {}}
        sample = {"disk": 1, "memory_pressure": False, "docker_memory": 10, "cpu": 1}
        with tempfile.TemporaryDirectory() as d, patch.object(lane, "HOME", Path(d)), patch.object(lane, "records", return_value=[row]), patch.object(resources, "measure", return_value=sample), patch.object(lane, "launch") as launch:
            lane.schedule()
            launch.assert_not_called()
            self.assertEqual(row["status"], "queued")
