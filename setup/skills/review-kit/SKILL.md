---
name: review-kit
description: Independently review a feature specification for readiness or review an implementation diff against its approved specification.
---

# Review Kit

Give a read-only readiness assessment. Keep changes, issue creation, and posting feedback separate unless the user requests them.

## Implementation review mode

When asked to review code, independently inspect the exact combined commit and
diff against the approved specification, verification plan and relevant code.
Trace acceptance scenarios, regressions, failure paths and test evidence; inspect
UI evidence when applicable. Report actionable findings ranked by impact with
file and line, observable consequence and a verification path. State the reviewed
commit, missing evidence and residual risks. Do not edit or approve your own
implementation. A changed commit requires fresh verification and review. For
Fleet, review after combined verification, repeat after fixes for up to three
rounds and escalate unresolved findings or scope changes.

## Specification review mode

## Locate the proposal

Prefer the supplied path or text. Otherwise check the active feature in `.specify/feature.json` and look for `specs/*/spec.md`. When several candidates remain plausible, ask which to review. A standalone proposal is sufficient.

Read the applicable constitution in `.specify/memory/constitution.md` and any sibling plan, tasks, contracts, or data model that inform the decision. Missing later-stage artifacts are normal during specification.

## Review independently

1. Reconstruct the user journey and success condition. Check whether current behavior already solves the problem. Identify the smallest scope that delivers the stated benefit.
2. Trace the proposed workflow through relevant code, tests, and public interfaces. Verify claims about dependencies and constraints. Label assumptions when evidence is unavailable.
3. Check each core requirement against an observable acceptance scenario. Look for ambiguous outcomes, conflicts, missing failure behavior, and unmeasurable success criteria. Include concrete counterexamples.
4. Check for material effects on existing users, permissions, data, compatibility, and recovery. Flag only risks relevant to this proposal.
5. Where a plan or task list exists, trace requirements to design decisions, work items, and verification. Identify uncovered requirements and scope additions using document IDs when available.

## Report

Lead with **Ready**, **Revise**, or **Reconsider** and the main reason. Use Revise for fixable gaps that block confident implementation. Reserve Reconsider for an unsupported need or fundamentally infeasible approach.

Rank findings by impact. For each, cite the requirement or file and line, describe an observable consequence, and propose the smallest correction and a way to verify it. Distinguish blockers from optional improvements. If there are no blockers, say so.

Close with unresolved decisions and missing evidence that could change the verdict. Avoid inventing requirements to fill gaps.

## Origin

This portable workflow draws on the independent design checks in [Microsoft's spec-review skill](https://github.com/microsoft/winappCli/blob/main/.github/skills/spec-review/SKILL.md) and applies them to [GitHub Spec Kit](https://github.com/github/spec-kit) artifacts.
