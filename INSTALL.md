# Restore Fleet on a Mac

Use a private copy of the complete Fleet checkout. Keep it where you want it to run.
The installer links commands to that location. Use Python 3.11 or newer.

1. Install Git, Docker Desktop, Codex CLI, and Herdr. Start Docker Desktop.
2. Sign in to Codex on this Mac. Add `$HOME/.local/bin` to your shell PATH.
3. From the checkout, run `python3 install.py --update-fleet`. Inspect the report.
   This installs the Fleet commands and personal skills without network access.
   The flag backs up previous Fleet and Review Kit skills under `$CODEX_HOME/fleet-backup-*` before replacement. User-added files are retained; changed shipped files remain available in the backups.
   Omit it to preserve all differing installed skills.
4. To restore missing tools from their publishers, run
   `python3 install.py --spec-kit --plugins`. This step requires network access.
   It installs the pinned Specify CLI from PyPI into a dedicated environment if absent.
   It asks Codex to add marketplace plugins and reports items that require manual action.
   The marketplace controls available versions and account access.
5. Sign in to Figma MCP. Restore missing Superset skills from the Superset app.
   Start a new Codex session and check the skill list and the Figma connection.
   Initialize Spec Kit only in repositories selected for that workflow.
6. Build the Docker image and follow the runtime instructions in this checkout.

## What travels

`setup/manifest.json` lists upstream sources, command paths, skill names and the observed
plugin versions. The installer uses a local snapshot of the installed upstream skill
instructions and runtime resources, including local edits to STE and Review Kit.
The Fleet skill comes from `skills/fleet`. Review upstream terms before redistributing.
Codex manages the system skills. The Herdr settings template applies only on first install.
No credentials, account state, existing projects, plugin caches or Docker volumes travel.

The default location for Codex skills is `~/.codex/skills`. Set `CODEX_HOME` to choose another.
The installer keeps conflicting commands and existing third-party skill edits in place.
Compare reported paths manually before replacing any local edits.
Symlink targets depend on the checkout location. If you move it, check the old links before
removing them and rerun the installer. To undo either skill upgrade, move the new skill aside and restore the reported
backup directory to its original location under `skills/`.
