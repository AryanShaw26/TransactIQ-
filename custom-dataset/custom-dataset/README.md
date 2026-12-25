# TransactIQ synthetic dataset generator V1.2

This folder is a reproducible generator for **synthetic research data**. It does not contain customer data and its fraud prevalence is not an estimate of real-world fraud. The implementation prepares data for experiments; it does not train or deploy models.

## Quick start

Python 3.10+ is required. From this directory:

```powershell
python -m pip install -r requirements.txt
python generate.py --config config/dev.yaml --output .
python -m pytest -q
```

Install `pyarrow` for Parquet. CSV is always supported. If PyYAML is unavailable, the shipped YAML files are read by the built-in subset parser. Use `--config config/default.yaml` for the configured full generation. Generated data and reports stay under this directory.

## Configuration and outputs

`config/dev.yaml` is a fast smoke configuration; `config/default.yaml` defines the 20-company base run. Both contain seed, period, entity/event targets, target prevalence, a case rate that controls case count, unequal scenario weights, exports, split ratios, and batch size. The manifest distinguishes base-event case rate from labelled-event prevalence. IDs are synthetic. The generator uses seed 42 by default.

Raw relational tables are written to `data/raw/`; domain-specific card, expense, invoice, and payment features to `data/features/`; chronological feature/target splits, company-held-out feature/target splits, and numeric Isolation Forest matrices to `data/splits/`. JSON and Markdown summary, quality, schema, and leakage reports are under `reports/generated/`. Install PyArrow to emit Parquet; CSV remains configurable.

## Model use

Feature files retain event/tenant metadata as join keys and contain no fraud label, case ID, or scenario ID. Join targets by `event_id` only for supervised evaluation. Features include temporal velocity, card/approval limits, cardholder mismatch, receipt/invoice duplicates, invoice price deviation, onboarding age, beneficiary changes, payment behavior, and geographic distance/travel speed where applicable. Domain-inapplicable all-null history fields are omitted; optional numeric values remain null. Categorical columns and stable Parquet types are listed per domain in the manifest; fit encoders/imputers/scalers on the training subset only. Isolation Forest matrices contain the manifest's numeric model columns plus `event_id` as a row key; training rows are legitimate-only. No preprocessing is fitted by generation.

## Scope and limitations

See `docs/architecture.md`, `docs/entity_schema.md`, `docs/fraud_scenarios.md`, `docs/feature_dictionary.md`, and `docs/leakage_assessment.md`. The built-in engine is intentionally lightweight; large default runs can be memory intensive because synthetic records are assembled in memory before export. The manifest records what actually ran. See the authoritative `deliverables.md` for the full acceptance contract.
