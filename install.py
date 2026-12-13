#!/usr/bin/env python3
"""Restore a Fleet checkout without transferring local accounts or credentials."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import venv

ROOT = Path(__file__).resolve().parent
SETUP = ROOT / "setup"
MANIFEST = json.loads((SETUP / "manifest.json").read_text())


def present(path):
    return path.exists() or path.is_symlink()


def preserve_extra_files(existing, prepared):
    # Copy user-added files without overwriting shipped files or following links.
    for item in existing.iterdir():
        target = prepared / item.name
        if not present(target):
            if item.is_symlink():
                target.symlink_to(os.readlink(item))
            elif item.is_dir():
                shutil.copytree(item, target, symlinks=True)
            elif item.is_file():
                shutil.copy2(item, target)
        elif item.is_dir() and not item.is_symlink() and target.is_dir() and not target.is_symlink():
            preserve_extra_files(item, target)


def install_skill(src, dest, replace=False):
    if not (src / "SKILL.md").is_file():
        raise FileNotFoundError(src / "SKILL.md")
    if dest.is_symlink():
        print("Review existing skill symlink", dest)
        return
    if present(dest):
        for f in src.rglob("*"):
            target = dest / f.relative_to(src)
            if f.is_file() and (not target.is_file() or target.read_bytes() != f.read_bytes()):
                break
        else:
            print("Current", dest.name)
            return
        if not replace:
            print("Preserved differing skill. Compare", dest, "with", src)
            return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as stage:
        prepared = Path(stage) / "copy"
        shutil.copytree(src, prepared)
        if dest.is_dir():
            preserve_extra_files(dest, prepared)
        backup = None
        if present(dest):
            backup = Path(tempfile.mkdtemp(prefix="fleet-backup-", dir=dest.parent.parent)) / dest.name
            dest.rename(backup)
            print("Previous skill saved at", backup)
        try:
            prepared.rename(dest)
        except OSError:
            if backup:
                backup.rename(dest)
            raise
    print("Installed", dest.name)


def link(src, dest):
    if not src.is_file() or not os.access(src, os.X_OK):
        raise SystemExit(f"Missing executable {src}")
    if present(dest):
        if not dest.is_symlink() or dest.resolve() != src.resolve():
            print("Existing command preserved. Review", dest)
        return
    dest.symlink_to(src)
    print("Linked", dest)


def restore(home, codex, args):
    bindir = home / ".local/bin"
    bindir.mkdir(parents=True, exist_ok=True)
    for name in MANIFEST["skills"]:
        src = (ROOT if name == "fleet" else SETUP) / "skills" / name
        install_skill(src, codex / "skills" / name, args.update_fleet and name in ("fleet", "review-kit"))
    for command, path in MANIFEST["commands"].items():
        link(ROOT / path, bindir / command)
    config = home / ".config/herdr/config.toml"
    if not present(config):
        config.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SETUP / "herdr.toml", config)
    missing = ["superset-" + name for name in MANIFEST["superset"]
               if not (home / ".agents/skills" / ("superset-" + name) / "SKILL.md").is_file()]
    if missing:
        print("Use the Superset app to restore", ", ".join(missing))
    for cmd in ["docker", "git", "herdr", "codex"]:
        if not shutil.which(cmd):
            print("Install or add to PATH:", cmd)
    if not shutil.which("specify") and not present(bindir / "specify"):
        if args.spec_kit:
            env = home / ".local/share/fleet/specify-venv"
            if present(env):
                raise SystemExit(f"Inspect existing environment {env} before retrying")
            venv.create(env, with_pip=True)
            subprocess.run([env / "bin/python", "-m", "pip", "install",
                            "specify-cli==" + MANIFEST["spec_kit_version"]], check=True)
            link(env / "bin/specify", bindir / "specify")
        else:
            print("Install Specify CLI with --spec-kit")
    market = MANIFEST["marketplace"]
    installed = {}
    if args.plugins and shutil.which("codex"):
        try:
            inventory = subprocess.check_output(["codex", "plugin", "list", "--json"], timeout=90)
            installed = {item["pluginId"]: item.get("enabled") for item in json.loads(inventory)["installed"]}
        except (subprocess.SubprocessError, OSError, ValueError, TypeError, KeyError):
            print("Could not verify existing plugins. Check them in Codex.")
            installed = None
    for plugin in MANIFEST["plugins"]:
        key = f"{plugin}@{market}"
        if installed and key in installed:
            print("Check sign-in for" if installed[key] else "Disabled. Check settings for", key)
            continue
        if args.plugins and installed is not None and shutil.which("codex"):
            try:
                subprocess.run(["codex", "plugin", "add", key], timeout=120, check=True)
                print("Check sign-in for", key)
                continue
            except (subprocess.SubprocessError, OSError):
                pass
        cache = codex / "plugins/cache" / market / plugin
        print("Cached. Check activation and sign-in:" if cache.is_dir()
              else "Install in Codex:", key)
    print("Sign in to Codex and Figma MCP on this Mac. Check Docker Desktop and PATH (~/.local/bin).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update-fleet", action="store_true", help="back up and upgrade differing Fleet and Review Kit skills")
    parser.add_argument("--plugins", action="store_true", help="ask Codex to add each listed plugin from its marketplace")
    parser.add_argument("--spec-kit", action="store_true", help="install Specify CLI from PyPI if missing")
    args = parser.parse_args()
    home = Path.home()
    restore(home, Path(os.getenv("CODEX_HOME") or home / ".codex"), args)


if __name__ == "__main__":
    main()
