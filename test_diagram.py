import unittest

import panel


class DiagramTests(unittest.TestCase):
    def setUp(self):
        self.root = dict(id="w2:p1", status="working", agent="codex")
        self.tasks = [
            dict(id=f"w2:p1/{i}", parent="w2:p1", agent="private-worker",
                 title=title, status=status, depends_on=[f"w2:p1/{n}" for n in deps])
            for i, (title, status, deps) in enumerate([
                ("Build TUI plugin", "done", []),
                ("Verify plugin", "running", [1]),
                ("Set up spec-kit", "done", []),
                ("Research spec-review skills", "working", []),
                ("Install/build review-kit", "pending", [3, 4]),
                ("Verify spec-kit + review", "pending", [5]),
            ], 1)
        ]

    def test_parallel_then_sequential(self):
        rows = list(panel._diagram([self.root, *self.tasks], 115))
        text = "\n".join(line for line, _ in rows)
        self.assertIn("│ ● Orchestrator · working │", text)
        self.assertIn("[✓ 1 Build TUI plugin]  [✓ 3 Set up spec-kit]  [● 4 Research", text)
        self.assertEqual(text.count("↓ then"), 2)
        self.assertIn("[○ 5 Install/build review-kit ← 3,4]", text)
        self.assertIn("[○ 6 Verify spec-kit + review ← 5]", text)
        self.assertNotIn("w2:p1", text)
        self.assertNotIn("private-worker", text)
        spans = next(style for _, style in rows if isinstance(style, list))
        self.assertEqual([tone for _, _, tone in spans], ["blue", "blue", "green"])

    def test_cycle_and_narrow(self):
        self.tasks[0].update(depends_on=["w2:p1/2"], title="文" * 50)
        data = {"lanes": [self.root, *self.tasks]}
        for width in [1, 8, 24, 44, 80]:
            lines = panel.render(data, width)
            self.assertTrue(all(panel._size(line) <= width for line in lines))
        self.assertIn("Dependency cycle", "\n".join(panel.render(data)))

    def test_orchestrator_only(self):
        text = "\n".join(panel.render({"lanes": [self.root]}))
        self.assertIn("Orchestrator", text)
        self.assertNotIn("dispatches", text)

    def test_sidebar_lanes_match_diagram(self):
        data = {"lanes": [self.root, *self.tasks]}
        lines = panel.render(data, width=45)
        start = next(i for i, line in enumerate(lines) if line.startswith("LANES  7"))
        self.assertIn("[○ 5 Install/build review-kit ← 3,4]", "\n".join(lines[:start]))
        self.assertLess(start + 7, 43)
        for i, task in enumerate(self.tasks, 1):
            line = lines[start + 1 + i]
            self.assertIn(f"{i} {task['title']}", line)
            self.assertTrue(line.endswith(task["status"]))
            self.assertEqual(panel._size(line), 45)
        self.assertTrue(any(line.startswith("CRON JOBS") for line in lines[start + 8:]))
