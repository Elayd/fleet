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
            with patch.object(lane, "HOME", Path(d)), patch.object(lane, "records", return_value=[row]), patch.object(lane, "cleanup") as cleanup, patch.object(lane, "owned", return_value=None):
                lane.reconcile()
                self.assertEqual(row["status"], "failed")
                cleanup.assert_not_called()

class ReviewRegressionTests(unittest.TestCase):
    def test_sidebar_samples_history_before_first_admission(self):
        import fleet, lane
        with tempfile.TemporaryDirectory() as d, patch.object(lane, "HOME", Path(d)), patch.object(resources.time, "time", side_effect=list(range(100, 162))), patch.object(fleet.metrics, "machine", return_value=(90, 50)):
            feed = fleet.Feed()
            for _ in range(61):
                feed.machine()
            sample = {"disk": 100, "memory_pressure": False, "docker_memory": 10, "cpu": 90}
            with patch.object(resources, "measure", return_value=sample):
                reasons = lane.admission([], {"profile": {}})
            self.assertIn("CPU above 85% for 60 seconds", reasons)

    def test_other_container_usage_excludes_reserved_lane(self):
        rows = [{"id": "abc", "container": "fleet-abc", "status": "running"}]
        responses = ["laneid\notherid", "abc", "/fleet-abc", "<no value>", "/database", '{"MemUsage":"3GiB / 8GiB"}']
        with patch.object(resources, "_command", side_effect=responses):
            self.assertEqual(resources.docker_other_memory(rows), 3 * resources.GIB)
        sample = {"disk": 100, "memory_pressure": False, "docker_memory": 4, "cpu": 1}
        self.assertIn("Docker memory reserve below 1 GiB", resources.reasons(rows, {"profile": {}}, 0, sample))

    def test_reconcile_checks_container_and_retains_uncertain_slots(self):
        import lane
        with tempfile.TemporaryDirectory() as d, patch.object(lane, "HOME", Path(d)):
            rows = [{"id": c * 32, "status": status} for c, status in [("a", "starting"), ("b", "stopping"), ("c", "running"), ("d", "starting")]]
            with patch.object(lane, "records", return_value=rows), patch.object(lane, "owned", side_effect=["a", "b", None, ValueError("Docker unavailable")]), patch.object(lane, "docker", return_value="true"):
                lane.reconcile()
            self.assertEqual([r["status"] for r in rows], ["running", "stopping", "failed", "starting"])
            self.assertEqual(lane.available(rows), 0)
