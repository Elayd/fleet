# STE Writing Rules (adapted for software docs)

These summarize the ASD-STE100 writing rules and adapt them to technical/software documentation.
They paraphrase the standard's intent — they do not reproduce its copyrighted text. Each rule
has a short statement and a non-STE → STE example.

## 1. Words

- **Use approved words only (pragmatic form: use plain, common words).** Prefer the simplest word
  that carries the meaning. See `word-substitutions.md`.
- **One word = one meaning.** Use a word with a single, consistent meaning. Do not use "about" to
  mean "approximately" in one place and "concerning" in another — pick one and reuse it.
- **One meaning = one word.** Do not use several words for one concept. Choose "config file" and
  never switch to "settings file" for the same thing.
- **Use approved parts of speech.** Do not turn nouns into verbs or verbs into nouns for style.
  - Bad: "Action the request." / "Let's dialogue about this."
  - Good: "Do the request." / "Let's discuss this."
- **Do not make new words by adding prefixes or suffixes** when a plain word exists.
  - Bad: "de-provision," "un-deploy." Good: "remove," "roll back."

## 2. Verbs

- **Use only simple tenses:** simple present, simple past, simple future, the imperative, and the
  past participle used as an adjective ("the installed package").
- **No progressive/continuous forms.** "The server is initializing" → "The server starts."
- **Avoid `-ing` as a verb.** `-ing` is allowed only as a technical noun ("a warning," "the
  opening") or inside a name. "By running the script…" → "Run the script to…".
- **Avoid hedging modals** (`should`, `could`, `might`, `may be able to`). State the action or the
  fact.
  - Bad: "You should be able to see the logs." Good: "The logs appear in the console."
- **Use active voice.** Passive is allowed in descriptions only when the actor is unknown or
  irrelevant.

## 3. Sentences

- **Keep sentences short.** Target ≤20 words in instructions, ≤25 in descriptions. These are
  targets for prose docs, not hard rejections.
- **One instruction per sentence** in procedures.
- **One topic per paragraph** in descriptions. Maximum ~6 sentences per paragraph.
- **Put the condition first.** "If X, do Y" — not "Do Y if X."
- **Do not omit words** to save space. Keep the subject, verb, and articles ("the," "a").
- **Connect related steps with clear links** ("Then," "After that,") rather than long compound
  sentences.

## 4. Noun phrases

- **Keep noun clusters to a maximum of 3 words.** Break longer strings with prepositions or a
  rewrite.
  - Bad: "the default user permission override flag"
  - Good: "the flag that overrides default user permissions"
- **Use articles.** "Open the config file" — not "Open config file."

## 5. Procedures

- Write each step as a command in the imperative.
- Use a numbered vertical list for ordered steps.
- Give one instruction per step. If a step has two actions, split it.
- State the result of a step only when the reader needs it to continue.

## 6. Descriptive writing

- Explain one topic per paragraph.
- Use active voice and present tense for how things work.
- Do not mix instructions into a description. Move any "do this" into a procedure.

## 7. Safety and notes (WARNING, CAUTION, NOTE)

- Start with the command or the condition — the important part first.
- Keep them short and specific.
  - Good: "Do not commit the `.env` file. It contains secrets."

## 8. Punctuation and lists

- Use simple punctuation. Avoid the em-dash pile-up and long parenthetical asides.
- Use bullet lists for unordered items and numbered lists for ordered steps.
- Introduce a list with a full sentence and a colon.

## 9. Spelling and consistency

- Use American spelling (`color`, `behavior`, `initialize`).
- Use one spelling, one capitalization, and one term for each concept across the whole document.
- Keep code identifiers, commands, and file names in `monospace`.
