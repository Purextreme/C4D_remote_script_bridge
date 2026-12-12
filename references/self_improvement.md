# Self-Improvement Rules

Use this file to capture reusable lessons discovered while operating Cinema 4D. Treat every captured lesson as a candidate, not as established SDK truth.

## When to Record

Ordinary successful work requires no entry. After making the main task safe and verifying its outcome, record a single reusable finding when either of these conditions applies.

- A C4D API, constant, call order, threading rule, bridge behavior or code pattern failed or contradicted guidance. A corrected alternative then succeeded with direct evidence.
- A focused probe verified previously undocumented behavior with version information and an observable result. A successful call alone is insufficient.

Keep the smallest useful evidence, such as an assertion, a scene comparison or an inspected probe result. Even a verified new behavior remains a candidate until separate review.

Also record a still-unresolved but repeatable contradiction when it could prevent unsafe scene changes. Mark it clearly as unresolved and include the evidence. Do not record ordinary typos, task-specific object names, user input mistakes, transient connection failures, guesses, or facts already covered by the SDK knowledge files.

Recording must never delay recovery or turn a failed attempt into a claimed success.

## How to Record

1. Check the relevant SDK notes for existing guidance. Do not list, read or update previous candidates during recording.
2. Name a new file `YYYY-MM-DD-HHMM-short-topic.md`, using local time and a lowercase hyphenated topic. Create `references/improvements/` when the first candidate is recorded. Create the file exclusively. On a name collision, append a numeric suffix and retry.
3. Keep the entry short and factual. Remove API keys, personal data, absolute machine paths, unrelated scene data, and large logs.
4. Save the entry under `references/improvements/` in the skill repository. Keep its candidate status until batch review.
5. Recording a candidate leaves the entire `references/c4d_sdk_knowledge/` tree unchanged.

Use this structure:

```markdown
# Short finding title

- Status: candidate | unresolved
- Observed: YYYY-MM-DD
- Cinema 4D: exact version, or unknown
- Area: API | constant | call-order | threading | bridge | recipe

## Context

What reusable operation was attempted.

## Prior behavior or question

Minimal API name and the exact failure, unexpected result or previously unverified question.

## Working approach

Minimal corrected code or directly observed behavior. For unresolved findings, describe the next safe check without presenting a hypothesis as fact.

## Evidence

Probe/script name and the smallest useful result, including whether `ok`, assertions, and `diagnostics.is_main_thread` passed when applicable.

## Scope

Known version limits, remaining uncertainty, and where this could eventually be absorbed.
```

## Review and Absorption

All SDK paths below are relative to `references/c4d_sdk_knowledge/` at the skill root.

Only on explicit batch review, read the top-level Markdown files in `references/improvements/` and group duplicates while preserving each source. Exclude `archive/` even if an older original still says `candidate`. For each finding:

1. Reproduce it with a focused script, preferably in a temporary document. A prior successful call is not a substitute for this check.
2. Check version sensitivity and official Maxon documentation when relevant.
3. Reject it if it is not repeatable, is task-specific, or duplicates existing knowledge.
4. Absorb only approved, independently reproduced behavior into the smallest relevant SDK `api/*.md` or `recipes/*.md` file. Remove only the resolved item from `pending_verify.md`. Keep genuine unresolved API questions there during explicit SDK review.
5. Add or retain a focused script under `verify_scripts/` when regression coverage is valuable.
6. Update `index.json` only if routing keywords or file routes change.
7. For each closed entry, set its status to `absorbed` or `rejected`, record the evidence and destination or reason, then move it without overwriting any file to `references/improvements/archive/` to preserve the evidence. Keep only pending candidates at the top level of `references/improvements/`.

Keep inconclusive findings marked `unresolved` with the next check.
