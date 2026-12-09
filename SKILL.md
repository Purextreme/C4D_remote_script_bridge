---
name: c4d-remote-executor
description: Operate a running Cinema 4D instance through the local C4D Python Remote Executor skill. Use when Codex needs to create, inspect, modify, organize, or validate Cinema 4D scene content by sending Python scripts to C4D; use the bundled C4D SDK cheatsheet first, verify uncertain APIs inside C4D, and consult official Maxon SDK docs only when local knowledge and focused probes are insufficient.
---

# C4D Remote Executor

## Overview

Use this self-contained skill to send Python scripts from Codex to a running Cinema 4D process. The C4D plugin listens on `127.0.0.1:4567`, and the client script sends a `.py` file to C4D for execution with `exec(code, globals_dict)`.

## Skill Resources

- Client: `scripts/send_to_c4d.py`
- C4D plugin folder: `assets/remote_executor/` (copy this complete folder directly into Cinema 4D's `plugins` directory)
- Product test suite: `tests/run_product_suite.py`
- Reusable C4D scripts: `scripts/c4d/`
- SDK cheatsheet: `references/c4d_sdk_knowledge/`
- SDK index: `references/c4d_sdk_knowledge/index.json`
- Self-improvement rules: `references/self_improvement.md`

Run commands from the `c4d-remote-executor` skill folder, which is also the repository root.

## Compatibility Policy

This is a personal skill for the current environment. Target the current bridge protocol and the currently verified Cinema 4D version directly. Do not add legacy request parsing, compatibility shims, migration paths, or fallback behavior unless the user explicitly changes this policy.

## Knowledge Lookup Policy

Before writing a C4D script, use the bundled cheatsheet as the first source of API truth.

1. Read `references/c4d_sdk_knowledge/index.json`.
2. Map the task keywords to the smallest relevant set of `api/*.md` and `recipes/*.md` files.
3. Read only those selected files.
4. Read `pending_verify.md` only when the task touches uncertain or flagged APIs.
5. Prefer entries marked `verified in C4D 2024.5.1`.
6. Do not read the whole cheatsheet unless the user explicitly asks for a broad audit.
7. Do not invent C4D API names. If the cheatsheet does not cover an API, write a focused probe script or consult official Maxon docs.
8. Use web lookup only after the local cheatsheet and focused C4D tests are insufficient. Restrict SDK lookup to official Maxon sources under `https://developers.maxon.net/docs/py/` and official examples when possible.

## Script Execution Caveat

The bridge executes each submitted file in a fresh namespace with `__name__ == "__c4d_remote_executor__"`. Do not rely on an `if __name__ == "__main__"` guard; define helpers if useful, but call the entry point at top level, for example `main()`.

The bridge receives source text. Its execution namespace has no `__file__`, and the submitted script's directory is not added to `sys.path`. To reuse a trusted local helper, pass its absolute path explicitly and load it with `importlib.util.spec_from_file_location()`, `module_from_spec()`, and `spec.loader.exec_module()`. Check that the spec and loader exist before loading.

## Automatic Pre-Mutation Protection

The client defaults to `intent=mutate` and `protect=true`. Before user code runs, the plugin saves a non-destructive C4D backup, reopens it, validates object and material counts, hashes it, and writes a JSON manifest. A protection failure raises `ProtectionError` and user code must not execute.

- Use `--read-only` only when the script cannot change documents, selections, settings, render state, files, or other C4D state.
- Use `--no-snapshot` with read-only probes when structured before/after snapshots add no value.
- Reuse one explicit `--operation-id` for resumable chunks of the same logical mutation. The bridge reuses one validated backup for the same document and operation for 24 hours.
- Treat a missing or malformed safety block as a mutating protected request. This is the fail-safe default.
- Use `--no-protect` only for isolated temporary-document tests or when the user explicitly accepts bypassing the backup. The response must contain a bypass warning.
- Protection complements Undo; mutating scripts must still use a correctly scoped Undo transaction.

## Workflow

1. Assume Cinema 4D must already be open and the complete `assets/remote_executor/` folder must be copied into Cinema 4D's `plugins` directory and loaded. Do not ask the user to create or assemble the `remote_executor` folder manually.
2. Use the cheatsheet lookup policy above to gather only the needed API/recipe context.
3. Classify the script as read-only or mutating. Do not mark a mutating script as read-only to avoid a backup.
4. Create or edit a task-specific script in a suitable workspace path.
5. Keep scripts small, focused, and repeatable.
6. Use Undo support for scene modifications:

```python
doc.StartUndo()
try:
    doc.AddUndo(c4d.UNDOTYPE_DELETEOBJ, obj)
    obj.Remove()
finally:
    doc.EndUndo()
c4d.EventAdd()
```

7. Run a syntax check for scripts that can compile outside C4D:

```powershell
py -3 -m py_compile path\to\your_script.py
```

8. Send the script to C4D from the skill folder. Mutating requests are protected automatically:

```powershell
py -3 scripts\send_to_c4d.py path\to\your_script.py
```

9. Inspect `execution_ok`, `verification_ok`, `protection`, diff, assertions, and warnings. Treat only `ok: true` as an overall successful request.
10. For version-sensitive behavior, run the bundled probe:

```powershell
py -3 scripts\send_to_c4d.py scripts\c4d\probe_c4d_version.py
```

Use the returned `sdk_docs_hint` only when official SDK lookup is warranted.

For a closed-loop scene change, return task data through `_result` and add assertions or an optional preview:

```powershell
py -3 scripts\send_to_c4d.py --detailed --assertions rules.json --preview path\to\script.py
```

Use assertions as the primary correctness signal. Use preview only when geometry, composition, visibility, or materials require visual evidence. A failed assertion or invalid preview produces `ok: false` and a nonzero client exit code.
Preview image inspection requires Pillow in the client Python environment. Structured snapshots, diffs, and assertions do not require Pillow.
The bridge accepts requests up to 4 MiB and applies transport read timeouts. Script execution itself is not cancellable; the client stops waiting after five minutes, but C4D may continue running the submitted script.

Preview verification uses Cinema 4D's viewport renderer by default because it is intended to validate the current scene view, not final-render output. Use the Standard Renderer only when the user explicitly requests it:

Preview images default to 1024 by 1024 pixels. Orthographic active views keep their front, back, left, right, top, or bottom orientation when the temporary preview camera frames the requested objects.

```powershell
py -3 scripts\send_to_c4d.py --preview --preview-renderer standard path\to\script.py
```

Do not select Standard, Physical, Redshift, or third-party renderers for unfamiliar visual verification unless the user asks to validate rendered output.

## Verification Rules

For named Octane Beauty or Cryptomatte channels, see the [OpenImageIO example](../task-cards/references/multilayer-exr-openimageio.md).

- If an API is listed in `pending_verify.md`, write a small verification script before using it in production-style scene scripts.
- Reusable verification scripts belong in `references/c4d_sdk_knowledge/verify_scripts`.
- Print clear results, catch exceptions, and clean up temporary scene data when practical.
- When verification succeeds, move the result into the relevant `api/*.md` or `recipes/*.md`, shorten `pending_verify.md`, and update `index.json` only when keywords or file routes change.
- Before sharing a changed skill, run the offline client tests, the quick product suite, and the full product suite. Every case must pass and `STATE-001` must prove the original document is unchanged. Use `references/product_test_plan.md` as the release gate.

## Self-Improvement

After the current task is verified, capture a reusable lesson when an API, constant, call order, threading rule, bridge behavior, or code pattern failed and a corrected alternative succeeded with direct evidence. Read `references/self_improvement.md` before recording it, then create one candidate file under `references/improvements/`. Do not load existing candidates during normal work, and do not promote a candidate into the SDK cheatsheet until a separate batch review reproduces and validates it.

## Long-Running Animation Operations

- Bridge v2 serializes every request through `MainThreadDispatcher`. Do not submit one request that evaluates a long frame range and writes thousands of keys, because it monopolizes C4D's main thread. A worker timeout does not cancel an already-running C4D Python call.
- Split animation baking into short, repeatable bridge calls. For Cloner-to-PSR work, create the result hierarchy and empty tracks first, then process a small frame chunk per request.
- Make each chunk resumable from scene state, such as the last key time on the first baked track. Do not depend on Python globals surviving between bridge requests.
- Treat `BridgeTimeout`, socket errors, and empty responses as unknown completion states. Stop queueing work, wait for C4D to become responsive, and re-read scene progress before retrying.
- Require `ok: true` and `diagnostics.is_main_thread: true` for every confirmed chunk, and use `diagnostics.execution_ms` to tune chunk size conservatively.
- Re-resolve and validate the target object in every call. The active selection can change while C4D evaluates the scene, for example from a Cloner to an effector.
- Restore the original document time in `finally`, use one Undo transaction per chunk, and verify the completed bake with key counts plus sampled matrix comparisons.
- Read `references/c4d_sdk_knowledge/recipes/bake_cloner_to_psr.md` before baking MoGraph Cloner animation.

## Useful Bundled Scripts

- `scripts/c4d/test_create_cube.py`: create a cube named `Remote_Test_Cube`.
- `scripts/c4d/create_remote_demo_scene.py`: create a small demo scene with primitives, materials, light, and camera.
- `scripts/c4d/delete_selected_objects.py`: delete currently selected objects with undo support.
- `scripts/c4d/probe_c4d_version.py`: return C4D version metadata and a first-choice official SDK docs URL.
- `scripts/c4d/create_verified_cheatsheet_demo.py`: create a small demo using verified object, material, tag, layer, and hierarchy APIs.
- `references/c4d_sdk_knowledge/recipes/bake_cloner_to_psr.md`: verified resumable workflow for converting constant-count Cloner instances into independent objects with PSR keys.
- `references/c4d_sdk_knowledge/verify_scripts/verify_bridge_v2_cloner_bake.py`: run a three-frame Cloner-to-PSR regression in a temporary document and confirm that the active document is unchanged.
- `tests/test_send_to_c4d.py`: offline client and Windows Unicode regression tests.
- `tests/run_product_suite.py`: isolated C4D product suite with JSON reports.

## Guardrails

- The bridge is local-only. Do not suggest exposing it to a network unless the user explicitly requests a security review and accepts the risk.
- Avoid long-running scripts unless the user expects C4D to be busy.
- Bridge v2 socket workers only handle transport and queueing. User scripts, verification, previews, and scene/document operations execute through `MainThreadDispatcher` on Cinema 4D's main thread. Keep all C4D API calls inside the dispatched script path; do not add scene access to socket handlers.
- For destructive actions, make the operation narrow and use undo when practical.
- Do not bypass automatic protection on a user document merely to make a request faster.
- If connection fails, ask whether Cinema 4D is open and whether the plugin console shows `C4D Remote Executor listening on 127.0.0.1:4567`.
