# Self-Improvement Rules

Use this file to capture reusable lessons discovered while operating Cinema 4D. Treat every captured lesson as a candidate, not as established SDK truth.

## When to Record

Create one new Markdown file under `references/improvements/` only when all of these are true:

- A C4D API, constant, call order, threading rule, bridge behavior, or reusable code pattern failed or behaved differently from the current skill guidance.
- A corrected alternative then succeeded with direct evidence, such as `ok: true`, an assertion, a focused probe, a scene diff, or an inspected result.
- The lesson is likely to be useful beyond the current task.

Also record a still-unresolved but repeatable contradiction when it could prevent unsafe scene changes. Mark it clearly as unresolved and include the evidence. Do not record ordinary typos, task-specific object names, user input mistakes, transient connection failures, guesses, or facts already covered by the SDK knowledge files.

Finish and verify the user's task before recording the lesson. Recording must not replace task verification or turn a failed attempt into a claimed success.

## How to Record

1. Check the relevant SDK notes for existing guidance. Do not list, read or update previous candidates during recording.
2. Name a new file `YYYY-MM-DD-HHMM-short-topic.md`, using local time and a lowercase hyphenated topic. Create `references/improvements/` when the first candidate is recorded. Create the file exclusively. On a name collision, append a numeric suffix and retry.
3. Keep the entry short and factual. Remove API keys, personal data, absolute machine paths, unrelated scene data, and large logs.
4. Save the entry under `references/improvements/` in the skill repository. Keep its candidate status until batch review.
5. Do not edit `index.json`, `api/*.md`, `recipes/*.md`, or `pending_verify.md` merely because a candidate was recorded.

Use this structure:

```markdown
# Short finding title

- Status: candidate | unresolved
- Observed: YYYY-MM-DD
- Cinema 4D: exact version, or unknown
- Area: API | constant | call-order | threading | bridge | recipe

## Context

What reusable operation was attempted.

## Failed approach

Minimal code or API name, plus the exact relevant error or wrong result.

## Working approach

Minimal corrected code or behavior. For unresolved findings, list the strongest current hypothesis instead.

## Evidence

Probe/script name and the smallest useful result, including whether `ok`, assertions, and `diagnostics.is_main_thread` passed when applicable.

## Scope

Known version limits, remaining uncertainty, and where this could eventually be absorbed.
```

## Review and Absorption

Only on explicit batch review, read the top-level Markdown files in `references/improvements/` and group duplicates while preserving each source. Exclude `archive/` even if an older original still says `candidate`. For each finding:

1. Reproduce it with a focused script, preferably in a temporary document.
2. Check version sensitivity and official Maxon documentation when relevant.
3. Reject it if it is not repeatable, is task-specific, or duplicates existing knowledge.
4. Absorb verified behavior into the smallest relevant `api/*.md` or `recipes/*.md` file. Put unresolved API questions in `pending_verify.md` instead.
5. Add or retain a focused script under `c4d_sdk_knowledge/verify_scripts/` when regression coverage is valuable.
6. Update `index.json` only if routing keywords or file routes change.
7. For each closed entry, set its status to `absorbed` or `rejected`, record the evidence and destination or reason, then move it without overwriting any file to `references/improvements/archive/` to preserve the evidence. Keep only pending candidates at the top level of `references/improvements/`.

Keep inconclusive findings marked `unresolved` with the next check.
