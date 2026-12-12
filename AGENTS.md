# Repository guidelines

Maintain the installable skill in this Git root. The [entry point](SKILL.md) covers operating rules. `agents/openai.yaml` holds UI metadata. The [script index](references/script-index.md) separates read-only probes, scene edits and tests. Keep local configurations, caches, generated scenes and machine paths out of the repository.

## Code and execution

- Target the current Bridge v2 protocol. Use Python 3, four spaces, snake_case and descriptive filenames. Keep client code in `scripts/` and distribute the complete `assets/remote_executor/` plugin folder.
- Keep the listener on loopback. Socket workers transport, parse, queue and return results. All C4D operations and checks run through `MainThreadDispatcher`. A timeout cannot cancel a running script. See the [architecture](references/bridge_v2_architecture.md) for implementation detail.
- Call the entry function at module level, scope undo carefully and finish changes with `c4d.EventAdd()`. Test syntax before submitting a script. Inspect both the client exit status and the structured result. The [verification guide](references/verification.md) covers assertions, preview and limitations. The [feasibility report](references/verification_feasibility_report.md) is historical background.

## SDK maintenance

Use the [SDK index](references/c4d_sdk_knowledge/index.json) to find only the relevant material. Ordinary work may produce an evidence-backed candidate under the [recording rules](references/self_improvement.md). It never triggers a scan of prior candidates or immediate changes to SDK notes. Only an explicitly requested batch review may reproduce, approve and absorb findings. Keep reusable regression probes in `references/c4d_sdk_knowledge/verify_scripts/`. Change the index only for keyword or path changes.

## Tests and release

From the root, run `python -X utf8 -m unittest discover -s tests -p "test_*.py" -v` offline. Check documentation against the actual command options and response fields. Before sharing a changed skill, follow the [product test plan](references/product_test_plan.md). Run offline tests, quick and full suites with the matching plugin, Pillow and an independent test document containing at least one object. Every case must pass, including `STATE-001` proving the original document stayed unchanged. A local documentation check alone does not establish release readiness.

Stage only intended paths. Keep private candidate notes and archives out of unrelated commits. Use short imperative commit subjects. For review, describe user impact, relevant versions, verification performed and any remaining live checks. Include sanitized output only when it clarifies behavior.
