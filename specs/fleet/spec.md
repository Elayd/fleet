# Fleet framework

Approved for local implementation. No remote publication was authorized.

## User scenarios

1. Paste a ticket, confirm one repository and clean commit during grilling,
   inspect a Spec Kit draft and independent Review Kit result, then approve
   implementation explicitly in the picker. Defer Jira integration.
2. Coordinate multiple tickets, including simultaneous tickets in one repo.
   Split independent work across fresh workers, each with a separate worktree
   and Docker environment. Integrate slices into one ticket branch. Ask once
   before pushing that commit and creating a single draft MR or PR.
3. For UI work access Figma MCP directly, verify the approved views in
   Chromium, keep evidence on the Mac and open Finder.
4. Restore the tools on another Mac from a local Git repository and installer.
   List any missing applications, plugins, skills and account sign-ins.

## Acceptance checks

- Withhold approval and confirm that writable dispatch fails. A new review
  changes the approval digest. Withhold publication and observe no remote changes.
- Use the existing Mac Codex session. Project commands require Docker with
  no fallback. Research and review have read-only checkout mounts. Permit
  dependency downloads and local tests. Keep host credentials, the Docker
  socket and unrelated worktrees outside the container.
- Dispatch four ready lanes across two tickets. At most three run, each at
  two CPUs and 2 GiB by default. Capacity returns after completion or failure.
  Preserve separate numbered lanes and dependency diagram in Herdr.
- Verify distinct ticket branches, an unchanged base checkout, preserved
  user edits and independent verification of the combined ticket head.
- Compare matching before and after browser dimensions with each Figma
  reference. Correct differences or obtain explicit acceptance. Keep PNGs,
  comparison, video and manual guide under ~/Documents/Fleet/<repo>/<ticket>/
  after cleanup. Ask separately before sharing evidence.
- Clean up only owned verified temporary resources, retaining ticket branches,
  logs and build cache. Resume interrupted cleanup. Stop failed environments,
  retain unmerged work and offer recovery.
- Restore a clean Mac home without copying credentials. Account for all
  configured skills and integrations or report necessary manual steps.
