# Frame a review viewport through its editor camera

- Status: candidate
- Observed: 2026-09-20
- Cinema 4D: 2024.5.1
- Area: API

## Context
Framing imported geometry from a Remote Executor main-thread request.

## Failed approach
FindPlugin(12148, PLUGINTYPE_COMMAND) returned Frame Geometry, but CallCommand(12148) returned False. Do not treat a resolved command ID as proof that the command executed.

## Working approach
Get the active BaseDraw editor camera with GetEditorCamera(), derive a framing matrix from model world bounds and the camera FOV, and set the editor camera matrix in a protected Undo transaction. Reuse the preview helper's camera basis construction.

## Evidence
A focused editor-camera probe returned the camera and FOV. The protected camera mutation returned ok=true, execution_ok=true, verification_ok=true, and is_main_thread=true; camera position matched the requested matrix within 1e-6. Model hierarchy and geometry validation passed independently.

## Scope
Observed on the active perspective viewport. Orthographic and other viewport contexts require separate validation.