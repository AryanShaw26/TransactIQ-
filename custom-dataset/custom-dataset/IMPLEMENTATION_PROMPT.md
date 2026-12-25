# AI Agent Prompt — TransactIQ Custom Dataset

## First: read the specification

Read `custom-dataset/deliverables.md` completely. It is the authoritative requirements document, deliverables checklist and acceptance contract. Do not ask the user to paste it into chat.

If `custom-dataset/deliverables.md` does not yet exist, create the folder and place the provided specification there before implementation.

## Mission

Implement the complete TransactIQ synthetic corporate-spending dataset project **inside `custom-dataset/` only**. Build a real, reproducible, configurable, tested pipeline—not just sample CSV files or placeholder modules.

The project must satisfy every requirement in `deliverables.md`, including:
- Multi-tenant enterprise entities and valid relationships.
- Realistic legitimate financial activity.
- All 15 configurable fraud scenarios and ground-truth labels.
- Raw relational tables and a unified financial-event dataset.
- Separate card, expense, invoice and payment modelling datasets.
- Causal historical and behavioural features.
- Chronological 70/15/15 splits and optional company-held-out evaluation.
- XGBoost/Isolation Forest-ready exports and metadata (do not train models).
- Parquet exports, configurable CSV, manifests, quality reports and leakage assessment.
- Complete documentation and automated tests.

## Execution instructions

1. Inspect the repository and relevant TransactIQ documentation. Do not modify files outside `custom-dataset/`.
2. Read `deliverables.md` and convert its requirements into a checklist.
3. Present a concise staged plan, then continue implementation. Do not stop at planning.
4. Implement actual functionality; no placeholder deliverables or fabricated reports.
5. Use YAML configuration and deterministic random seeds.
6. Build a small development dataset first. Validate relationships, arithmetic, labels, temporal causality and exports; fix failures.
7. Use Parquet as primary storage, batch/chunk large operations and avoid unnecessary full-data memory loads.
8. Keep labels, fraud scenario/case IDs and post-event investigation data out of predictors.
9. Historical features must use only information strictly earlier than the scored event. Exclude same-timestamp peers by default.
10. Fit learned preprocessing only on training data. Preserve causal history forward across chronological splits, never backwards.
11. Validate tenant consistency across all related records.
12. Run automated tests and a small end-to-end smoke test. Run full default generation if resources permit.
13. Do not claim tests, generation or validation passed unless actually executed and inspected.
14. If resource constraints prevent a full run, provide exact commands/configuration and clearly identify what remains unexecuted.

## Non-negotiable constraints

- Use fictional names and synthetic identifiers only; never create real card/bank credentials, personal data or real tax IDs.
- Fraud must be represented by coherent financial patterns, not random positive labels.
- Track injected cases, affected records and labelled events separately.
- Do not silently repair intentional fraud mutations or unexpected data-quality failures.
- Do not present synthetic prevalence as real-world prevalence.
- Do not train or deploy models unless requested.
- Preserve existing TransactIQ feature contracts where practical; document mismatches.

## Completion

Work through every requirement in `deliverables.md`. Finish with an implementation report containing generated files, row counts, fraud/scenario statistics, feature counts, split boundaries, quality/leakage results, test results, runtime/memory observations and unresolved limitations.

**Begin now: inspect the project, read `custom-dataset/deliverables.md`, create the checklist and implement the complete project.**
