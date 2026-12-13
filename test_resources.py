import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import resources

class CapacityTests(unittest.TestCase):
    def test_capacity_reasons_and_reservations(self):
        with patch.object(resources, "measure", return_value={"disk": 19, "memory_pressure": True, "docker_memory": 5, "cpu": 90}), patch.dict("os.environ", {"FLEET_MIN_DISK_GIB":"20", "FLEET_DOCKER_RESERVE_GIB":"1"}):
            reasons = resources.reasons([{"status":"running", "profile":{"memory":"3g"}}], {"profile":{"memory":"2g"}}, 61)
        self.assertIn("free disk below 20 GiB", reasons)
        self.assertIn("elevated memory pressure", reasons)
        self.assertIn("Docker memory reserve below 1 GiB", reasons)
        self.assertIn("CPU above 85% for 60 seconds", reasons)

    def test_cpu_must_be_sustained(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "cpu.json"
            self.assertEqual(resources.cpu_duration(path, 90, 100), 0)
            for t in range(101, 160):
                duration = resources.cpu_duration(path, 90, t)
            self.assertEqual(duration, 59)
            self.assertEqual(resources.cpu_duration(path, 10, 160), 0)
            self.assertEqual(resources.cpu_duration(path, 90, 200), 0)

    def test_memory_units(self):
        self.assertEqual(resources.memory_bytes("512m"), 512 * 1024**2)
        self.assertEqual(resources.memory_bytes("2g"), 2 * 1024**3)

class SchedulerTests(unittest.TestCase):
    def test_queue_rechecks_and_launches_when_pressure_clears(self):
        import lane
        with tempfile.TemporaryDirectory() as d:
            row = {"id": "a" * 32, "created": 1, "status": "queued", "profile": {}}
            samples = [
                {"disk": 1, "memory_pressure": False, "docker_memory": 10, "cpu": 1},
                {"disk": 100, "memory_pressure": False, "docker_memory": 10, "cpu": 1},
            ]
            launched = []
            with patch.object(lane, "HOME", Path(d)), patch.object(lane, "records", return_value=[row]), patch.object(resources, "measure", side_effect=samples), patch.object(lane, "launch", side_effect=lambda r: launched.append(r["id"])):
                lane.schedule()
                self.assertEqual(launched, [])
                self.assertIn("free disk below 20 GiB", row["queue_reasons"])
                lane.schedule()
                self.assertEqual(launched, [row["id"]])

    def test_interrupted_operations_are_retained(self):
        import lane
        with tempfile.TemporaryDirectory() as d:
            row = {"id": "b" * 32, "status": "integrating"}
            with patch.object(lane, "HOME", Path(d)), patch.object(lane, "records", return_value=[row]), patch.object(lane, "cleanup") as cleanup:
                lane.reconcile()
                self.assertEqual(row["status"], "failed")
                cleanup.assert_not_called()
