import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import publish


def task(key, **extra):
    return dict(id=key, title=key, agent=key, status="pending", **extra)


class PublishTests(unittest.TestCase):
    def test_links_preserve_order_and_other_panes(self):
        lanes = [task("check", depends_on=["b", "a", "b"]), task("a"), task("b")]
        with tempfile.TemporaryDirectory() as tmp, patch.object(
                publish, "STATE", Path(tmp) / "state.json"):
            publish.publish("p1", {"lanes": lanes})
            publish.publish("p2", {"lanes": [task("a")]})
            lanes[1]["status"] = "done"
            publish.publish("p1", {"lanes": lanes})
            rows = json.loads(publish.STATE.read_text())["lanes"]
        self.assertEqual([r["id"] for r in rows], ["p1/check", "p1/a", "p1/b", "p2/a"])
        self.assertEqual(rows[0]["depends_on"], ["p1/b", "p1/a"])
        self.assertNotIn("depends_on", rows[-1])

    def test_bad_dependencies(self):
        for deps in ["a", [None], ["missing"], ["b"], ["a"]]:
            with self.subTest(deps=deps), self.assertRaises(ValueError):
                publish.snapshot("p", {"lanes": [
                    task("a", depends_on=["b"]), task("b", depends_on=deps)]})
