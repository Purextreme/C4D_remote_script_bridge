# Repository Guidelines

## Project Structure & Module Organization

This repository packages the `c4d-remote-executor` Codex skill. Keep all
deliverables inside `skills/c4d-remote-executor/`:

- `SKILL.md` defines the agent workflow and safety rules.
- `scripts/send_to_c4d.py` is the local Python client; runnable C4D examples
  live in `scripts/c4d/`.
- `assets/remote_executor/` is the complete Cinema 4D plugin folder containing
  the plugin and its verification and preview modules; copy this folder directly
  into Cinema 4D's `plugins` directory.
- `references/c4d_sdk_knowledge/` contains the indexed SDK notes: `api/` for
  API behavior, `recipes/` for reusable patterns, and `verify_scripts/` for
  focused C4D probes.
- `agents/openai.yaml` supplies skill metadata.

Do not add generated C4D scenes, caches, or local configuration files to the
repository. Do not hard-code user profiles, drive letters, C4D preference
paths, or other machine-specific locations.

## Development & Verification Commands

Use PowerShell from the repository root. Compile a script before sending it:

```powershell
py -3 -m py_compile skills\c4d-remote-executor\scripts\c4d\test_create_cube.py
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py skills\c4d-remote-executor\scripts\c4d\test_create_cube.py
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py skills\c4d-remote-executor\scripts\c4d\probe_c4d_version.py
py -3 skills\c4d-remote-executor\scripts\send_to_c4d.py skills\c4d-remote-executor\references\c4d_sdk_knowledge\verify_scripts\verify_bridge_v2_cloner_bake.py
```

Use an available Python 3 interpreter, preferably from a venv; do not assume a
specific local minor version. The first command checks Python syntax. The
latter commands require a running C4D instance with the plugin loaded on
`127.0.0.1:4567`. The bridge protocol is JSON-only: inspect `execution_ok`,
`verification_ok`, assertions, diff, warnings, and optional preview, and treat
only `ok: true` plus a zero client exit code as overall success. Preview image
inspection additionally requires Pillow in the client environment.

## Coding Style & Naming Conventions

Use Python with four-space indentation, snake_case functions and variables,
and descriptive script names such as `create_material_tag.py`. Keep submitted
C4D scripts small and repeatable. Because the bridge uses `exec`, invoke task
logic at module level (for example, `main()`); do not rely solely on an
`if __name__ == "__main__"` guard. Scene-changing scripts should use C4D undo
blocks and end with `c4d.EventAdd()`.

## Testing & SDK Documentation

There is no conventional unit-test suite. Use the focused probes under
`references/c4d_sdk_knowledge/verify_scripts/`, test behavior in C4D, return or
print clear results, and clean up temporary objects when practical.
Read `references/c4d_sdk_knowledge/index.json` first and consult only the
relevant API or recipe files. For an unverified API, add a probe under
`verify_scripts/`, then record confirmed behavior in the matching reference
document and update `index.json` only if routing keywords change.

Bridge v2 socket workers only handle transport, JSON parsing, queueing, and
returning results. User scripts, verification, previews, and all scene or
document operations execute through `MainThreadDispatcher` on Cinema 4D's main
thread. Keep C4D API access out of socket handlers. Requests have a five-minute
worker wait timeout, but an already-running C4D Python call cannot be safely
cancelled or rolled back automatically.

## Commits & Pull Requests

Use short imperative commit subjects matching the existing history, e.g.
`Add version-aware C4D SDK checks` or `Trim README structure note`. Keep each
commit focused. Pull requests should explain the user-visible skill change,
list C4D/Python versions used for verification, link relevant issues, and
include console output or screenshots when scene behavior changed. Never expose
the local bridge beyond its loopback binding without an explicit security
review.
