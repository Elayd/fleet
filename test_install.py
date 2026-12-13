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

    def test_upgrades_both_skills_with_backups_and_custom_files(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        root = Path(temp)
        home = root / "home"
        codex = home / ".codex"
        src = root / "checkout"
        for name in ("fleet", "review-kit"):
            source = src / name
            source.mkdir(parents=True)
            (source / "SKILL.md").write_text("new " + name)
            dest = codex / "skills" / name
            dest.mkdir(parents=True)
            (dest / "SKILL.md").write_text("custom " + name)
            (dest / "personal.txt").write_text("keep")
            install.install_skill(source, dest, replace=True)
            self.assertEqual((dest / "SKILL.md").read_text(), "new " + name)
            self.assertEqual((dest / "personal.txt").read_text(), "keep")
            backups = list(codex.glob("fleet-backup-*/" + name + "/SKILL.md"))
            self.assertEqual([p.read_text() for p in backups], ["custom " + name])

    def test_restore_upgrades_review_kit_when_requested(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        home = Path(temp) / "home"
        codex = home / ".codex"
        dest = codex / "skills/review-kit"
        dest.mkdir(parents=True)
        (dest / "SKILL.md").write_text("local review")
        args = argparse.Namespace(update_fleet=True, plugins=False, spec_kit=False)
        with contextlib.redirect_stdout(io.StringIO()):
            install.restore(home, codex, args)
        self.assertEqual((dest / "SKILL.md").read_text(), (install.SETUP / "skills/review-kit/SKILL.md").read_text())
        self.assertEqual([p.read_text() for p in codex.glob("fleet-backup-*/review-kit/SKILL.md")], ["local review"])
