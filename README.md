# Fleet

Fleet coordinates Codex agents on a Mac. One ticket targets one repository
and produces one local `fleet/KEY` branch. Independent slices can run in
parallel, each in its own Git worktree. The agents use the Mac’s Codex session
and run project commands in Docker. The agents themselves retain their Mac
permissions.

## Install on a Mac

Use a permanent checkout because the installer links commands to it.

1. Install Git 2.38+, Python 3.11+, Docker Desktop, Codex CLI, and Herdr.
2. Start Docker Desktop and sign in to Codex on this Mac.
3. Clone the private repository using your Git host account. Copy the clone
   URL from the repository’s **Code** menu and substitute it below.

```sh
git clone <repository-url> ~/Documents/projects/fleet
cd ~/Documents/projects/fleet

python3 install.py --update-fleet
python3 install.py --spec-kit --plugins

docker build -t fleet-base:local - < Dockerfile
docker build -t fleet-evidence:local - < Dockerfile.evidence
```

Add the following to `~/.zshrc` and start a fresh terminal before launching
Codex or Herdr. The installer places the command links in this directory.

```sh
export PATH="$HOME/.local/bin:$PATH"
```

The first install command restores Fleet and the bundled skills locally.
`--update-fleet` backs up existing Fleet and Review Kit skills before replacing
shipped files and preserves files you added. The second command installs
the pinned Specify CLI if it is missing, requests missing managed plugins,
and reports anything that needs manual setup. Start a fresh Codex session
after installing. Connect Figma MCP with your account, restore Superset skills
through the Superset app if needed, and install your custom Jira add-on
separately. Fleet currently accepts pasted Jira text.

Verify the commands and Docker are reachable.

```sh
codex login status
specify version
docker info --format '{{.OperatingSystem}}'
fleet-view --help
fleet-lane --help
fleet-ticket --help
fleet-evidence --help
```

Copy `~/Documents/Fleet/` separately to bring existing specs, checklists,
reviews, and media. Clone your project repositories separately. Sign in
afresh for account integrations and leave the old Mac’s credentials,
plugin caches, and `~/.local/state/fleet/` lane records on the old Mac.
See [Mac installation](INSTALL.md) for what the installer restores and how
to recover the previous skill versions.

## Run a ticket

1. Invoke `$fleet` in Codex and paste the ticket. Include the repository,
   target branch, verification requirements, and Figma frame links for UI work.
2. Answer the Codex question picker. Fleet uses `$grilling`, drafts a Spec Kit
   spec with an explicit verification plan, and sends it to Review Kit.
   Approve the reviewed spec before implementation starts.
3. Fleet sends independent, end-to-end slices to fresh workers, with Terra
   medium for implementation and fixes. Planning, verification, and review
   inherit the orchestrator’s model. Workers and reviewers pick where TDD
   applies. An independent verifier replays the same test against the starting
   and final code when TDD is selected.
4. Fleet integrates slices into one ticket branch, verifies the combined
   result, captures required UI evidence, and assigns a fresh Review Kit
   reviewer. After fixes, it checks the revised commit again. It reports when
   the branch is ready and asks before pushing or opening a draft PR or MR.

Spec Kit’s per-ticket workspace lives under
`~/Documents/Fleet/<repository>/<ticket>/`. Run the Spec Kit skills from
that workspace so specs, plans, reviews, and `tasks.md` stay outside the
project repository. The checklist closes only after the required evidence is
recorded for the current ticket commit. UI evidence includes before and after
screenshots, a Figma comparison, a video, and manual steps. Fleet opens
the capture folder in Finder. See [browser evidence](EVIDENCE.md) and
the [Fleet skill](skills/fleet/SKILL.md) for the full workflow and commands.

Run `fleet-view --open` in Herdr to open the sidebar, or use
`fleet-view --print` for one snapshot. The sidebar also samples CPU so Fleet
can observe sustained load before a lane requests a slot.

## Tune capacity and project tooling

Set these variables in the environment that launches both Codex and Herdr.
Use the same settings across launchers so they agree on capacity.

| Variable | Default | Effect |
| --- | --- | --- |
| `FLEET_SLOTS` | `3` | Shared count of concurrently running lanes and browser captures |
| `FLEET_MIN_DISK_GIB` | `20` | Minimum free disk before starting a lane |
| `FLEET_DOCKER_RESERVE_GIB` | `1` | Docker RAM headroom Fleet leaves after admitting a lane |
| `FLEET_MAX_CPU_PERCENT` | `85` | CPU load threshold for pausing new starts |
| `FLEET_CPU_SECONDS` | `60` | Sustained CPU load duration used for admission |

Each default lane gets 2 CPUs and 2 GiB RAM. Fleet also checks Mac memory
pressure. Capacity checks queue new work while running lanes continue.
For example, set `export FLEET_SLOTS=2` if you want to reserve capacity for
other Docker services.

For a custom toolchain, build a local Linux image containing the project’s
tools and a `sleep` that accepts `infinity`. Save a profile outside the
project, for example to `~/.config/fleet/shop.json`.

```json
{"image":"shop-tools:local","cpus":2,"memory":"2g","network":"bridge"}
```

Supply the profile when drafting the ticket with
`fleet-ticket draft KEY REPO --base SHA --profile ~/.config/fleet/shop.json`.
Use `"network":"none"` for offline commands. Keep access credentials out of
profiles and worktrees. See [lane settings and operations](LANES.md).

## Inspect, recover, and clean up

```sh
fleet-ticket show KEY
fleet-lane status
fleet-lane status ID
docker container ls --all --filter name=fleet-
```

- A queued lane needs a worker slot and sufficient resources. Check the
  queue reason in Herdr or the lane status before starting more work.
- A stopped lane can remain visible during integration and verification.
  Final verified cleanup removes owned clean lane worktrees and containers.
  Logs, ticket branches, UI evidence, and build cache remain available.
- Inspect failed or dirty lanes before retrying with `fleet-lane retry ID`.
  To resume interrupted, authorized cleanup for a verified lane, run
  `fleet-lane cleanup ID`. Keep unrelated containers and worktrees intact.
- If a command is missing, check `PATH` and its symlink target. Rerun the
  installer from the permanent checkout. If a lane cannot start, confirm
  Docker Desktop is running and build the image listed in the lane profile.

## Update and test Fleet

Pull from your private repository, rerun the installer, rebuild the images
with the commands above, and open a fresh Codex session. Run the tests from
the Fleet checkout.

```sh
docker run --rm --network none -v "$PWD:/app:ro" -w /app \
  fleet-base:local python3 -B -m unittest
./smoke-lanes.sh
```

For the browser and H.264 smoke test, see [browser evidence](EVIDENCE.md).
