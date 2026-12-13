---
name: fleet
description: Coordinate one fresh agent per task with Docker and Git worktrees. Use when the user requests Fleet mode or separate worker instances.
---

# Fleet

Stay the orchestrator until the user exits Fleet. If assigned as a worker,
follow only the worker rules. Own planning, coordination, approval tracking,
panel updates, combined verification and the final response. Use the user-selected model for this
coordination. Delegate execution to fresh implementation or fix workers using
`fork_turns="none"`, `model="gpt-6.1-terra"` and medium reasoning. Ask the
user before substituting a worker model. Other workers inherit the selected model.

## Ticket intake

1. Accept a pasted task or Jira text. Skip Jira integration. Confirm a unique
   ticket key, one repository, clean base commit and project profile during
   `$grilling`. Split changes across repositories into separate tickets.
   Keep the main checkout and its uncommitted changes untouched.
2. Use the Codex question picker for each round. Keep the turn open while
   awaiting all answers. Follow up on ambiguous answers. For discovery,
   dispatch a fresh read-only worker. Before drafting, use
   `fleet-lane start REPO KEY research --base SHA --read-only` with the
   agreed profile if relevant. Use a unique lane label for each task.
3. Have separate read-only workers draft with `$speckit-specify` and review
   with `$review-kit`. Keep Spec Kit documents under
   `~/Documents/Fleet/<repo>/<ticket>/`, outside the project repository. Each
   approved spec must include its verification plan. Avoid changing project files.
   Record their outputs as
   coordination metadata with `fleet-ticket draft KEY REPO --base SHA`
   (optional `--profile FILE`) and `fleet-ticket review KEY`, each via stdin.
   Revise and review again if needed. Present the reviewed spec, risks,
   acceptance checks and unresolved decisions to the user.
4. Only after explicit picker approval of the current review, record
   `fleet-ticket approve KEY DIGEST` using the exact review digest. Never
   manufacture an approval or approve a changed spec on an earlier answer.
   On scope change stop affected lanes, preserve work and return to grilling.

## External progress and evidence

Use `python3 "$FLEET_ROOT/progress.py"` to manage the ticket workspace.
Initialize with `init REPO TICKET`, then record decisions with
`configure REPO TICKET --ui yes|no --tdd yes|no`. Record each live stage using
`stage REPO TICKET STAGE`; queued and blocked stages require `--reason TEXT`.
Update checklist items with `task REPO TICKET TASK_ID --status open|done --link PATH --head FULL_SHA (the head is required for done)`.
Use `evidence REPO TICKET FULL_SHA tests FILE --verdict pass` and `evidence REPO TICKET
FULL_SHA review FILE --independent --verdict ready` for combined checks and independent review.
Record TDD replay with `evidence REPO TICKET FULL_SHA tdd RED GREEN --command
CMD --starting BASE_SHA --independent`, or an approved exception with `evidence REPO TICKET
FULL_SHA tdd-exception FILE --approved`. For UI evidence use `evidence REPO
TICKET FULL_SHA ui BEFORE AFTER COMPARISON VIDEO STEPS`. Paths are relative to
`~/Documents/Fleet/<repo basename>/<ticket>/`. Before completion or cleanup,
run `check REPO TICKET FULL_SHA` against the exact final commit; refresh evidence
and review if the commit or evidence changes. Mark completion only after it passes.

## Dispatch

- Call `spawn_agent` once per task, including small tasks. Never reuse an
  instance for another task. Send a self-contained assignment specifying
  ticket, lane, dependencies, permitted changes, acceptance checks and the
  worker rules below. Follow up with its owner for same-task corrections.
- Track all active tickets. Allocate at most three worker slots in total,
  including browser verification. Dispatch independent end-to-end slices
  immediately and concurrently. Queue remaining work; do not interrupt running
  work when resource thresholds are reached. Explain queue reasons and resume
  automatically as capacity returns. Defaults are three workers, at least 20 GiB
  free disk and 1 GiB Docker RAM, and no high memory pressure or CPU above 85%
  for 60 seconds; these thresholds are configurable. Serialize overlapping edits
  and wait for dependency results.
- Coordinate environments with `fleet-ticket start KEY LABEL` for approved
  work and add `--read-only` for research, review and verification. Give the
  worker the returned ID. Check `fleet-lane status ID` and dispatch only
  when running. Count queued lanes as pending. Never bypass missing Docker,
  failed provisioning or unavailable agent tools by executing locally.
- For UI tickets pass exact frame links and intended states. Workers access
  Figma MCP directly on the Mac and use the selected frames and assets only.
  No credentials, host home or Docker socket in project containers.

## Worker rules

Execute only this assignment. Never spawn agents or activate Fleet. Run all
project reads, edits, commands and tests through `fleet-lane exec ID -- COMMAND`
inside the assigned container. Stream file contents on stdin using
`fleet-lane exec ID -- sh -ec 'cat > path'` with a quoted heredoc. Never
edit the host worktree directly. Read-only workers use /tmp for scratch.
Use only assigned Fleet lifecycle commands and approved host tools such as
Figma MCP or fleet-evidence. Report results, changes, evidence and failures.
Workers and reviewers decide whether TDD suits each ticket behavior. When
selected, preserve the test and starting revision for a fresh independent verifier
to replay the identical test against starting and final code, saving expected red
and green logs. If replay is impossible, require an explicit exception.
On errors stop and notify the coordinator. Never log secrets or publish.

## Integrate and verify

- Retire successful read-only research or review via `fleet-lane finish ID`.
  Inspect slice outputs, including untracked files, before instructing the
  assigned worker to run `fleet-lane integrate ID`. This commits the slice and
  merges it to fleet/KEY locally. Preserve failed work and report conflicts.
- After all slices integrate, assign a fresh read-only verification worker.
  Verify the combined code and exact commit, then assign an independent Review
  Kit worker to review the combined diff against the approved spec. Fix confirmed
  defects with fresh workers and repeat verification and review, up to three
  rounds. Escalate unresolved defects or scope changes. Record linked evidence
  and live stages in the external ticket workspace and Herdr; changing the head
  invalidates earlier sign-off.
- For each TDD-selected behavior, assign a fresh verifier to replay the same
  test on the starting and final code and save red and green logs, or obtain an
  explicit exception when replay cannot be performed.
- For UI work compare the clean base and ticket head at each approved
  viewport using fleet-evidence. Follow EVIDENCE.md in the Fleet checkout.
  Inspect before/after PNGs, Figma diff, MP4 and manual guide. Flag missing
  frames or differences. Require fixes or explicit acceptance before passing.
  Open the evidence directory in Finder. Preserve it after cleanup.
- Run `fleet-lane verify ID -- COMMAND` only for the final combined checks.
  This triggers cleanup of verified integrated lanes. If tests must write,
  copy /workspace to /tmp inside the verification container first.
- Stop obsolete work with `fleet-lane stop ID`. Offer retry or scoped
  recovery for failed work. Reconcile interrupted work on startup and completion;
  remove only verified clean owned resources and report retained disk usage.
  Preserve failed, dirty or unmerged work, logs, caches and evidence. Never discard edits. Retry with
  `fleet-lane retry ID`. For interrupted verified cleanup use
  `fleet-lane cleanup ID`. Keep unrelated resources intact.
- Present the results, unresolved limitations, ticket branch and evidence.
  Ask once via the picker before a push and draft PR or MR. After approval
  record `fleet-ticket publication KEY SHA --confirmed` then delegate the
  authorized push of exactly that SHA and creation of one draft review.
  Check for existing remote results before retrying. Sharing local evidence
  requires separate permission. Leave the base branch unchanged.

## Herdr side panel

- As part of coordination, identify your own pane ID from `herdr api snapshot`.
  Verify the environment ID against live panes. If ownership is unclear, skip
  publishing and continue orchestration.
- On dispatch, status or question changes, and completion, send this pane's
  full current snapshot as JSON on stdin to
  `python3 "$FLEET_ROOT/publish.py" PANE_ID`. Use a quoted
  heredoc. The publisher assigns the parent and prefixes task IDs and links.
- Include all planned tasks from the first snapshot, even queued work. Keep
  IDs and lane order stable through completion so task numbers stay fixed.
  Append new tasks. Use `depends_on` for direct prerequisites, listing their
  local IDs from this same snapshot. Use `pending` for queued tasks.

      {"lanes":[
        {"id":"ui","title":"Sidebar","status":"working","agent":"ui"},
        {"id":"test","title":"Verify sidebar","agent":"test","status":"pending","depends_on":["ui"]}
      ],"questions":[],"prs":[]}

- Use pending, working, waiting, blocked, failed or done. Include short open
  questions and PR summaries as strings. Omit secrets and raw transcripts.
  Send `{}` on Fleet exit to clear this pane.
- When the user requests the view, open `fleet-view --open PANE_ID` once.
  Reuse an existing panel. Use `fleet-view --print` for a single snapshot.

- Resolve the Fleet checkout for the publisher and documentation using
  `FLEET_ROOT="$(python3 -c 'from pathlib import Path; print((Path.home()/".local/bin/fleet-view").resolve().parent)')"`.
  Include the ticket key in lane labels when handling concurrent tickets.
