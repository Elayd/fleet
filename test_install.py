import argparse
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import install


class InstallerTest(unittest.TestCase):
    def test_restore(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temp)
        home = root / "home"
        commands = home / ".local/bin"
        codex = home / "my-codex"
        skills = codex / "skills"
        # Test in a throwaway clone with stand-ins for companion branches.
        src = root / "checkout"
        src.mkdir()
        (src / "skills/fleet").mkdir(parents=True)
        (src / "skills/fleet/SKILL.md").write_text("new")
        for path in install.MANIFEST["commands"].values():
            exe = src / path
            exe.touch()
            exe.chmod(0o755)
        self.enterContext(patch.object(install, "ROOT", src))
        output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        args = argparse.Namespace(update_fleet=False, plugins=False, spec_kit=False)
        install.restore(home, codex, args)
        self.assertEqual(len(list(skills.glob("*/SKILL.md"))), 14)
        self.assertTrue((skills / "ste/references/checklist.md").exists())
        self.assertIn("figma@", output.getvalue())
        self.assertIn("superset-10x", output.getvalue())
        for cmd, name in install.MANIFEST["commands"].items():
            self.assertEqual((commands / cmd).resolve(), src / name)
        for name in ["fleet", "humanizer"]:
            (skills / name / "SKILL.md").write_text("local edits")
        config = home / ".config/herdr/config.toml"
        config.write_text("custom")
        install.restore(home, codex, args)
        self.assertEqual((skills / "fleet/SKILL.md").read_text(), "local edits")
        args.update_fleet = True
        install.restore(home, codex, args)
        install.restore(home, codex, args)
        self.assertEqual([p.read_text() for p in codex.glob("fleet-backup-*/fleet/SKILL.md")], ["local edits"])
        self.assertEqual((skills / "fleet/SKILL.md").read_text(), "new")
        self.assertEqual((skills / "humanizer/SKILL.md").read_text(), "local edits")
        self.assertEqual(config.read_text(), "custom")
