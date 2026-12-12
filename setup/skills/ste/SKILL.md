---
name: ste
description: >
  Apply ASD-STE100 Simplified Technical English to documentation — pragmatic STE
  adapted for software docs. Use when the user asks to: write technical docs;
  rewrite docs to sound less AI-generated; clean a README; write API or SDK
  documentation; write setup, install, or deployment instructions; write
  troubleshooting steps; write architecture or system design docs; write developer
  onboarding material; convert rough notes into docs; or make documentation clearer,
  shorter, or more precise. Also triggers on "STE", "ASD-STE100", "Simplified
  Technical English", "controlled language".
metadata:
  version: "0.1.0"
---

# STE — Simplified Technical English (ASD-STE100) for Docs

Write, rewrite, and check technical documentation with **Simplified Technical English (STE)**.
STE is a controlled language from the ASD-STE100 standard (Issue 9, January 2025). It makes
text clear, consistent, and easy to read — for native and non-native readers alike. The full
standard has 53 writing rules and a controlled dictionary of ~900 approved words.

The standard was built for aerospace maintenance manuals, so its strict form is imperative-only
with hard word limits. This skill applies STE **pragmatically** to software docs: keep the
principles that make prose clear (short sentences, active voice, one idea per sentence, plain
words, consistent terms), but treat the word limits as targets — not hard rejections — so
READMEs and design docs still read like prose, not a parts list.

## Use this skill when the user asks to

- Write technical docs
- Rewrite docs to sound less AI-generated
- Clean a README
- Write API or SDK documentation
- Write setup, install, or deployment instructions
- Write troubleshooting steps
- Write architecture or system design docs
- Write developer onboarding material
- Convert rough notes into docs
- Make documentation clearer, shorter, or more precise

## Core principles

Apply these in every rewrite. Each has a rationale and a micro-example.

1. **One idea per sentence. Keep sentences short.** Aim for ≤20 words in instructions and
   ≤25 in descriptions. Long sentences hide the point.
   - Bad: "After you have configured the environment variables, which are described in the
     table above, you can then start the server, but make sure the database is running first."
   - Good: "Set the environment variables from the table above. Start the database. Then start
     the server."

2. **Active voice. Imperative for instructions.** Name the actor and the action.
   - Bad: "The migration should be run before the app is started."
   - Good: "Run the migration before you start the app."

3. **One instruction per sentence. Conditions first.** Put the condition before the command so
   the reader knows when to act before they read what to do.
   - Bad: "Clear the cache if the build fails and then retry."
   - Good: "If the build fails, clear the cache. Then run the build again."

4. **One word, one meaning. Keep terminology consistent.** Do not alternate synonyms for the
   same thing. Pick one term per concept and reuse it.
   - Bad: mixing "config" / "settings" / "preferences" for the same file.
   - Good: call it "the config file" everywhere.

5. **Plain words.** Replace inflated or vague words with simple ones (`utilize`→`use`,
   `leverage`→`use`, `commence`→`start`, `prior to`→`before`, `in order to`→`to`). See
   `references/word-substitutions.md`.

6. **Simple tenses. Cut hedging.** Use present, past, and future. Remove needless modals
   (`should`, `could`, `may be able to`) and `-ing` verbs.
   - Bad: "This may potentially be causing the timeout."
   - Good: "This causes the timeout." (Or state the uncertainty plainly: "This is one cause of
     the timeout.")

7. **Keep articles and complete sentences.** Do not telegraph by dropping "the," "a," or the
   subject. "Restart the service" — not "Restart service."

8. **Keep noun clusters to 3 words.** Break longer strings with prepositions.
   - Bad: "the user account settings migration script"
   - Good: "the migration script for user-account settings"

9. **Use vertical lists for sequences.** Numbered steps for order; bullets for unordered items.
   Start each step with a command.

10. **Start warnings and notes with the command or condition.** Put the important part first.
    - Good: "Do not delete this directory. It stores the local database."

11. **American spelling.** `color`, `behavior`, `initialize`.

## Procedures vs. descriptions

Classify the passage before you write. The rules differ.

| | Procedure (instructions) | Description (explanation) |
|---|---|---|
| Purpose | Tell the reader what to do | Explain how something works |
| Voice | Active, imperative ("Run the command") | Active preferred; passive only when the actor is unknown |
| Sentence target | ≤20 words | ≤25 words |
| Structure | One instruction per sentence | One topic per paragraph |

Do not mix the two in one passage. A "Setup" section is procedural; an "Architecture" section is
descriptive.

## Making docs sound less AI-generated

This is the same job as STE cleanup — most "AI tells" are exactly what STE removes. Apply these:

- **Cut the throat-clearing.** Delete openers like "It's worth noting that," "In today's fast-
  paced world," "When it comes to." Start with the point.
- **Cut filler and hedging.** Remove "very," "really," "quite," "simply," "just," "essentially."
- **Drop inflated vocabulary.** No "delve," "leverage," "seamless," "robust," "utilize,"
  "harness the power of." See the AI-tell table in `references/word-substitutions.md`.
- **One claim per sentence.** AI text stacks clauses; split them.
- **Stop the synonym churn.** AI rephrases the same term for "variety." STE forbids it — reuse
  one term.
- **Prefer concrete verbs over abstractions.** "The system enables users to leverage caching" →
  "Cache the results to speed up reads."
- **Remove the summarizing outro.** No "In conclusion" / "Overall, this makes it a powerful tool."

## Workflow

**To rewrite text:**

1. Classify each passage as procedural or descriptive.
2. Split sentences that pass the length targets or hold more than one idea.
3. Convert passive to active; convert modals and `-ing` verbs to simple tenses.
4. Replace non-approved and inflated words (`references/word-substitutions.md`).
5. Split combined instructions into one instruction per sentence.
6. Move conditions to the front.
7. Restore any dropped subjects, verbs, or articles.
8. Make terminology consistent across the whole document.
9. Verify against `references/checklist.md`.

**To check text (not rewrite):** report each issue as three parts — the rule broken, the
offending text, and a compliant rewrite. Do not silently edit.

## Examples

| Non-STE | STE |
|---|---|
| "In order to utilize the API, you will first need to obtain an API key, which can be generated in the dashboard." | "To use the API, first generate an API key in the dashboard." |
| "It's worth noting that the service leverages a robust caching layer to seamlessly improve performance." | "The service caches responses to improve performance." |
| "The container should be rebuilt if the Dockerfile has been modified." | "If you change the Dockerfile, rebuild the container." |
| "Configuration of the environment variables must be completed prior to deployment." | "Set the environment variables before you deploy." |

## Copyright and accuracy

- **Owner:** ASD-STE100 is copyrighted and trademarked by **ASD** (AeroSpace and Defence
  Industries Association of Europe), Brussels — EU Trade Mark No. 017966390. It is maintained by
  the **STEMG** (Simplified Technical English Maintenance Group). Current edition: **Issue 9
  (January 2025)**.
- This skill is an **unofficial aid**, not affiliated with or endorsed by ASD or STEMG.
- **The dictionary is copyrighted and is NOT bundled or reproduced here.** The standard's terms
  allow distributing it only as complete, unchanged copies and forbid reprinting it "in part or
  in whole" inside your own documentation. This skill therefore teaches the rules in its own
  words and uses original, common-knowledge word swaps as examples only.
- **Get the real thing (free):** the full standard is free of charge by request at
  **asd-ste100.org**. Download your own copy for authoritative word rulings.
- **Permission:** using STE to write documentation needs no permission. Building or selling a
  product based on STE (for example, a commercial checker) does require permission from ASD.
- No tool guarantees STE compliance. The human writer owns final approval. Say so when you
  deliver checked text.

## Reference files

Load these as needed — do not load all of them by default.

- **`references/writing-rules.md`** — the STE rules in detail, by section, with non-STE→STE
  examples. Load for rewrites.
- **`references/word-substitutions.md`** — plain-word swaps and the AI-tell replacement table.
  Load for rewrites and de-AI cleanup.
- **`references/checklist.md`** — the pass/fail self-review checklist and common errors. Load for
  compliance reviews.
