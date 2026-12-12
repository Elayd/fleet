# Fleet lane runtime

Run from a Mac with Git 2.38+, Python 3.10+ and a local Docker Desktop engine.
Build the shared image once with `docker build -t fleet-base:local - < Dockerfile`.
Rebuild it after updates. `./smoke-lanes.sh` exercises two disposable tickets.

## Start

For a read-only research task, use `fleet-lane start /path/to/repo ABC-123 research --base SHA --read-only`.
Read the JSON return value. Use `id` to route commands and check that `status` is
`running`. A `queued` lane gets a worktree only after a slot opens. The scheduler
runs after a start, retry, integration, stop or verification. Three jobs run by
default. Set `FLEET_SLOTS` consistently across launchers to change this limit.

For writes, replace `--read-only` with `--approval FILE`. The approval record must
describe the approved ticket, the repository's absolute real path and the full
base SHA. This record tracks the user's decision. It does not authenticate a
caller with write access to the Mac. Use a unique ticket key per repository.

Pass a trusted JSON file with `--profile FILE` for custom toolchains. Example:

    {"image":"fleet-base:local","cpus":2,"memory":"2g","network":"bridge"}

Use a local Linux image containing `sleep infinity`. Use network `none` for
offline tools. The default bridge permits outbound traffic. Do not copy secrets
into the checkout. The container runs with the host numeric UID and GID and a
temporary HOME. A worktree's Git database stays outside the mount.

## Run and integrate

- Run project operations via `fleet-lane exec ID -- COMMAND [ARG...]`.
  The working directory is /workspace. For example, use
  `fleet-lane exec ID -- sh -ec 'printf "ok\\n" > result.txt'`.
  Inspect changes before integration. Git bookkeeping runs on the host.
- `fleet-lane finish ID` retires a successful read-only research lane.
- `fleet-lane integrate ID` stops a writable container, commits nonignored changes
  and updates the local fleet/TICKET branch. Independent slices merge there.
  A conflict preserves the lane for recovery. No push happens.
- Start a fresh read-only verifier at the ticket head. Run
  `fleet-lane verify ID -- sh -ec 'cp -R /workspace /tmp/test && cd /tmp/test && python -m unittest'`.
  Supply project-specific checks and verify any UI evidence before this final
  step. Success removes that verifier and its ticket's verified temporary lanes.
  A changed ticket head blocks cleanup.

## Recovery

`fleet-lane status [ID]` shows current records. State and command logs stay in
`~/.local/state/fleet/lanes/`. Reserve `FLEET_LANE_HOME` overrides for disposable
tests. Separate state roots cannot coordinate slots.

Use `fleet-lane retry ID` after a failed command or `fleet-lane stop ID` followed
by retry after an interrupted start. Inspect the error and worktree before retry.
Retry preserves the worktree and resumes the container. A verifier for a stale
commit needs to be retired with finish and replaced. A merge conflict requires
manual resolution on the lane branch before another integration attempt.
Never discard a failed lane without user approval.

Use `fleet-lane cleanup ID` to resume interrupted verified cleanup. Resolve
unexpected files first, including ignored build output. Prefer /tmp for scratch
files. Docker errors always halt the requested operation. These commands do not
sandbox the Mac-side Codex process. Worker instructions must route every project
operation through the launcher.

Approvals are pinned by SHA-256 at dispatch. Changing or deleting an approval
prevents queued starts, retries and integration. Restore the exact file before
retry. The ticket branch must still descend from the approved base.

For the host visual helper, `with lane.external_slot():` reserves a slot for
one Docker process and schedules waiting lanes on exit. Finish unused lanes
before starting helpers. The helper waits for a slot when all slots are busy.
