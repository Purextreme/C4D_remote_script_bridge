# Load sibling scripts by explicit path in bridge jobs

- Status: candidate
- Observed: 2026-08-25
- Cinema 4D: 2024.5.1
- Area: bridge

## Context

A bridge-submitted diagnostic script reused functions from another Python script stored in the same user scripts folder.

## Failed approach

`import Analyze_VisibilityScanner as scanner` failed with `ModuleNotFoundError: No module named 'Analyze_VisibilityScanner'`. The bridge fresh execution namespace did not make the submitted file's folder importable.

## Working approach

Load the dependency from an explicit path with `importlib.util.spec_from_file_location()`, `module_from_spec()`, and `spec.loader.exec_module()`. The corrected job entered and completed the diagnostic pipeline.

## Evidence

`Debug_VisibilityScanner.py`: the first protected request failed before execution with `ModuleNotFoundError` and a zero scene diff. The corrected protected request ran on the main thread, produced a completed timing dialog, and cleanup verification found 125 objects, 11 materials, no temporary scan nodes/tags/materials, and all 127 texture tags restored.

## Scope

Observed with the local bridge fresh-namespace executor in Cinema 4D 2024.5.1. A future bridge recipe should distinguish normal Script Manager imports from submitted-file execution and avoid relying on the current working directory or sibling-module discovery.
