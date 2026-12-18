# Chapter Planning vNext Baseline and Cleanup Report

Date: 2026-12-16

Status: baseline captured and restored; approved pre-deployment cleanup completed; current Italus runtime verified.

## Baseline

Baseline root:

`C:\Users\jajanson\.codex\visualizations\2026\11\20\01a1f9c3-b1c6-7170-a492-3be677f80946\chapter_planning_vnext_baseline_20261216`

Artifacts:

- Current source archive: approximately 95.49 MB
- Active project-data archive: approximately 7.34 MB
- Branches-and-tags Git bundle: approximately 87.25 MB
- Environment and production NLI manifest
- Historical `.test_runs` evidence index for 18 runs
- Cleanup dry-run and applied manifests
- Compact Git cleanup summary
- Restore evidence

The Git bundle verified successfully. The baseline restored into an isolated directory, checked out the captured `feature/ui-shell` branch with Windows long-path support, restored source and project data, and returned HTTP 200 on alternate port 18010.

## Cleanup performed

Nineteen exact workspace targets were removed:

- `.test_runs`
- `.pytest_cache`
- `.test-artifacts`
- Three unused temporary model copies
- Thirteen obsolete dot-prefixed patch backup and rollback directories

Protected paths were excluded, including `.git`, `.venv`, `.idea`, `.superpowers`, active project data, and `data/models/nli-deberta-v3-xsmall-onnx`.

Git cleanup:

- Two Codex-only turn-diff refs removed
- 3,828 unreachable objects pruned
- Protected branches, remote refs, tags, and HEAD remained unchanged
- `.git` object storage reduced from approximately 3.06 GB to one approximately 87.28 MB pack
- No reachable branch-history rewrite was required

Disk space:

- Before audit/cleanup: approximately 96.48 GB free
- Peak observed after artifact and Git cleanup: approximately 104.88 GB free
- Final verification with Italus and Ollama running: approximately 103.30 GB free
- Final observed improvement over the pre-cleanup reading: approximately 6.82 GB

## Data integrity

The pre-cleanup active project-data archive contains 546 files. A post-cleanup byte comparison found:

- Missing files: 0
- Changed files: 0
- Provider generation receipts still present: 56
- Semantic validation receipts still present: 149

Historical receipts in the active project were not edited or deleted.

## Runtime verification

- Python: 3.11.0
- Italus application import: PASS (`Narrative Studio API`)
- Production NLI readiness: PASS
- Production NLI digest: `59852373fd5860af411a786cb7bbd779bd2f83db221a4f6871e6c6ce6e423617`
- Ollama listener: PASS on `localhost:11434`
- Ollama models visible at final verification: `llama3.2:latest`, `gemma3:4b`, `italus-gemma3:latest`, `gemma3-validator:latest`, `nomic-embed-text:latest`
- Italus backend: PASS on `http://127.0.0.1:8010/`
- Chapter 4 planner endpoint: PASS for Book 1, Chapter 4

## Automated verification

Command:

`python -m pytest tests/test_predeployment_cleanup_scripts.py tests/test_generation_enforcement_regressions.py tests/test_approved_continuity_state_ui.py tests/test_validation_version_state_ui.py tests/test_generation_progress_ui.py -q`

Result:

- 38 tests passed
- 14 subtests passed
- 0 failures
- The final cleanup/restore/Git-optimization script suite was rerun after its last change: 6 passed, 0 failed.

## Readiness decision

The workspace is ready to begin Chapter Planning vNext Task 1 in an isolated feature worktree with `chapter_planning_vnext` defaulted off. This report establishes cleanup and restoration readiness only; it does not claim that the Chapter Planning enhancement itself has been implemented or tested.
