# TransactIQ Custom Dataset — Deliverables & Technical Specification

**Project directory:** `custom-dataset/`  
**Purpose:** Build a reproducible synthetic, multi-tenant corporate-spending data generator for TransactIQ fraud-detection research and ML training.

## 1. Mission

Create a complete, modular, tested Python pipeline that simulates enterprise financial activity and produces labelled datasets for XGBoost, Isolation Forest, rule-based detection and hybrid-scoring experiments.

This is synthetic research data, not real customer data or a claim about real-world fraud prevalence. Use fictional names and synthetic identifiers only. Never generate real card credentials, bank details, personal data or real tax identifiers.

## 2. Scope and boundaries

All implementation and generated outputs must stay inside `custom-dataset/`. Inspect relevant TransactIQ documentation where available, but do not modify existing application code, model artifacts or files outside this folder. Preserve existing feature contracts where practical and document any mismatch.

In scope: entity generation, legitimate financial simulation, fraud injection, labels, event datasets, domain-specific datasets, causal features, splits, validation, leakage checks, exports, documentation and tests.

Do not train or deploy models unless separately requested. Prepare model-ready data only.

## 3. Default configurable scale

| Entity/event | Default target |
|---|---:|
| Companies | 20 |
| Departments | 200 |
| Employees | 2,000 |
| Vendors | 500 |
| Corporate cards | 2,500 |
| Card transactions | 600,000 |
| Expense claims | 100,000 |
| Expense items | 200,000 |
| Vendor invoices | 100,000 |
| Invoice items | 250,000 |
| Payments | 150,000 |

These are configurable targets, not hard-coded limits. Child rows and approval/label records are not unique financial events. Support small development runs and larger multi-million-row runs.

Configuration must include random seed (default 42), simulation period, entity/event counts, company and employee profiles, vendor mix, currency policy, business rules, legitimate activity distributions, fraud scenario frequencies/severity, target prevalence, batch sizes, exports and split ratios. Save a run configuration/manifest with each generation.

## 4. Entity architecture

Implement these entities with documented fields, types, primary keys, foreign keys and uniqueness rules:

1. Company: `company_id`, name, industry, country, base currency, created timestamp.
2. Department: `department_id`, `company_id`, name, budget.
3. Employee: `employee_id`, `company_id`, `department_id`, role, salary band, joining date, approval limit, status.
4. CorporateCard: `card_id`, `company_id`, `employee_id`, card limit/type, issue date, status.
5. Vendor: `vendor_id`, name, country, category, synthetic tax ID, created timestamp.
6. CompanyVendor: `company_vendor_id`, `company_id`, `vendor_id`, onboarding date, risk status, payment terms.
7. CardTransaction: transaction ID, company/employee/card/vendor references, amount, currency, timestamp, category, status.
8. ExpenseClaim: claim ID, company/employee references, claim date, total amount, status.
9. ExpenseItem: item ID, claim ID, category, amount, description, synthetic receipt reference.
10. VendorInvoice: invoice ID, company/vendor relationship, invoice number/date/due date/total/status.
11. InvoiceItem: item ID, invoice ID, description, quantity, unit price and line total.
12. Payment: payment ID, company, beneficiary type/ID, payment type, amount/currency/date, reference type/ID, status.
13. Approval: approval ID, company, record type/ID, approver employee, decision and timestamp.
14. FraudCase: case ID, company, category, severity, status and opened timestamp.
15. FraudLabel: label ID, company, record type/ID, binary label, category, severity, case ID and label source.

### Relationship and tenant rules

- Company has departments, employees and company-vendor relationships.
- Employee belongs to a company and department.
- Card belongs to an employee in the same company.
- Vendor may serve multiple companies through CompanyVendor.
- Normal vendor transactions require an active company-vendor relationship. Unauthorized vendor use is allowed only as a deliberate, labelled scenario.
- Claims contain expense items; invoices contain invoice items.
- Payments have valid beneficiaries and references where applicable.
- Approvals refer to valid records and same-company approvers.
- Fraud cases may group multiple affected records.
- Validate tenant consistency across every relationship. Do not allow accidental cross-company references.
- Use synthetic tokens and fictional tax identifiers, never real credentials or identifiers.

## 5. Legitimate activity simulation

Generate plausible business activity before injecting fraud. Vary companies by industry, size, budgets, currency and policies; employees by role, department, seniority, salary band, tenure, schedule and approval limit; vendors by category, location, onboarding age, payment terms and historical activity.

Model different spending patterns by role and department. Maintain coherent timestamps, statuses, currencies, amounts and relationships. Normal activity should generally respect policies; fraud scenarios may deliberately violate them and must be labelled.

Financial arithmetic:
- Claim totals reconcile to expense items unless a documented fraud mutation alters the submitted claim.
- Invoice totals reconcile to line items unless a labelled invoice-manipulation scenario alters them.
- Normal payments cannot exceed outstanding balances; represent partial payments and repeated attempts distinctly.
- Define currency precision and rounding.
- Do not silently repair intentional fraud mutations or unexpected errors.

## 6. Fraud scenario engine — 15 required scenarios

Implement each as a dedicated, configurable, documented and tested generator:

| ID | Scenario |
|---|---|
| F01 | Duplicate invoice submission |
| F02 | Duplicate expense claim |
| F03 | Split purchases to evade approval limits |
| F04 | Ghost/unauthorized vendor payment |
| F05 | Suspicious activity soon after vendor onboarding |
| F06 | Employee spending unusually high versus prior behaviour |
| F07 | High-frequency transaction burst |
| F08 | Unusual off-hours financial activity |
| F09 | Corporate card misuse |
| F10 | Spending/approval limit manipulation |
| F11 | Inflated invoice quantity, unit price or total |
| F12 | Duplicate vendor payment |
| F13 | Employee-vendor collusion pattern |
| F14 | Geographically impossible travel pattern |
| F15 | Unusual payment amount, timing or frequency |

Each scenario must define applicable record types, preconditions, injection mechanism, configurable frequency/volume, severity, affected record IDs, ground-truth labels, expected indicators, plausible legitimate lookalikes and tests. Create coherent financial patterns, not random positive labels. Some scenarios must affect multiple linked records.

Track separately: number of injected cases, affected records and labelled fraud events. Define overlap/multi-label behaviour explicitly to avoid accidental double-counting.

Default target: approximately 2% fraud among clearly defined modelling events, configurable by scenario and event type. Report actual prevalence; never force a target by relabelling legitimate rows or corrupting arithmetic.

## 7. Ground-truth labels

Keep labels and scenario metadata separate from predictors. Include `is_fraud`, `fraud_category`, `fraud_severity`, `fraud_case_id`, `label_source`, `record_type`, `record_id`. Use a documented convention for legitimate rows. Support a primary category and documented handling of overlapping scenarios.

Never include labels, scenario/case IDs, investigation status, post-event outcomes or direct derivatives of injected labels in model inputs.

## 8. Data products

### Raw relational tables

Export companies, departments, employees, vendors, company_vendors, corporate_cards, card_transactions, expense_claims, expense_items, vendor_invoices, invoice_items, payments, approvals, fraud_cases and fraud_labels.

Parquet is the primary format. CSV is configurable. Include schemas, row counts and file manifest.

### Unified financial-event dataset

Represent `CARD_TRANSACTION`, `EXPENSE_CLAIM`, `VENDOR_INVOICE` and `PAYMENT` in a common event-level table with at least:
`event_id`, `company_id`, `event_type`, `event_timestamp`, `amount`, `currency`, nullable employee/vendor references, category, source record ID and target kept separately from predictors. Use null only when a field is genuinely inapplicable.

### Domain-specific modelling datasets

Create separate card-transaction, expense-claim, vendor-invoice and payment feature datasets. Do not force incompatible feature semantics into one matrix. Document shared and domain-specific features.

For each dataset export feature order, categorical columns, target definition, split metadata, timestamps and preprocessing guidance.

## 9. Feature engineering

Create documented features available at scoring time.

- Employee: prior count, prior average/max amount, recent count/sum, frequency/velocity, amount deviation, tenure and policy ratios.
- Vendor: prior count, prior average invoice/payment amount, recent frequency, onboarding age, historical growth and causally computed distinct employee count.
- Time: hour, weekday, month, weekend, off-hours and cyclic encodings.
- Financial: amount/employee-average, amount/vendor-average, amount/card-limit, amount/approval-limit, duplicate indicators and recent velocity.
- Relationships: prior employee-vendor count/spend, vendor concentration, shared-vendor activity and prior approval relationships.

For every feature document name, definition/formula, dtype, applicable event types, source fields, null behaviour, categorical/numeric status, online availability and leakage cutoff. Keep raw IDs as join keys, not numeric model predictors.

## 10. Strict temporal leakage prevention

Critical requirements:
- Historical features use only information strictly earlier than the event being scored.
- By default, same-timestamp peer events must not contribute to one another's historical features. If deterministic within-timestamp ordering is used, document its business justification.
- No future invoice/payment/approval, fraud label, scenario ID, investigation outcome, full-dataset fraud rate or target encoding may enter predictors.
- Fit imputers, encoders, scalers and other learned preprocessing on training data only.
- Later validation/test events may use genuinely earlier history, as an online system would, but cannot affect earlier events.
- Distinguish event-time features from post-event outcomes.
- Add hand-constructed temporal-causality tests and a leakage assessment report. Do not claim zero leakage without evidence.

## 11. Splits

Primary evaluation: chronological 70% train, 15% validation, 15% test. Sort by event time; keep equal-timestamp groups together at split boundaries and document ratio deviations. Save exact time boundaries and counts. Historical state flows forward from earlier to later events, never backwards. Fit learned preprocessing on training only.

Also implement optional company-held-out evaluation, keeping all events for a selected company in one split. Document class/scenario balance and limitations due to the number of companies. Do not replace the chronological primary split with random stratification.

## 12. Model readiness

### XGBoost
Provide explicit targets, feature order, categorical columns, training-only preprocessing metadata and missing-value handling. Exclude identifiers and label metadata.

### Isolation Forest
Provide numerical matrices and a documented normal-only training subset by default. Labels may be used for evaluation, never as predictors or fitting inputs.

Do not train models unless requested. Isolation Forest remains experimental; do not assume it belongs in production.

## 13. Validation and quality gates

Automate checks for:
- Primary/foreign key integrity and uniqueness.
- Tenant consistency.
- Employee/department/card/vendor relationships.
- Beneficiary and payment-reference validity.
- Invoice/claim arithmetic.
- Timestamps, currencies and invalid amounts.
- Accidental duplicates vs intentional fraud duplicates.
- Missing/infinite values.
- Label/category/case consistency.
- Scenario coverage and fraud prevalence.
- Split boundaries and company isolation.
- Feature order and categorical alignment.
- Temporal causality and predictor leakage.

Distinguish intentional fraud mutations from accidental corruption. Reports must state expected intentional exceptions and unexpected failures. Critical unexpected failures must fail the pipeline. Never silently repair errors.

## 14. Export and run metadata

Use Parquet/PyArrow as primary storage; configurable CSV exports. Batch large operations and avoid loading every table into memory simultaneously.

Write a JSON manifest with configuration snapshot, seed, generator version, row counts, schemas, file paths/formats/sizes, time range, split boundaries, fraud prevalence, scenario counts and validation outcomes.

## 15. Required folder structure

Use or improve:

```text
custom-dataset/
├── deliverables.md
├── IMPLEMENTATION_PROMPT.md
├── config/
├── src/
│   ├── generators/
│   ├── fraud_engine/
│   ├── feature_engineering/
│   ├── validation/
│   ├── splitting/
│   └── exporters/
├── data/
│   ├── raw/
│   ├── processed/
│   ├── features/
│   └── splits/
├── reports/
│   ├── data_quality/
│   ├── fraud_distribution/
│   └── dataset_summary/
├── schemas/
├── tests/
├── notebooks/
├── scripts/
├── docs/
├── requirements.txt
├── README.md
└── generate.py
```

Add appropriate ignore rules for generated data and temporary files without overwriting existing ignore rules.

## 16. Documentation deliverables

Create:
1. README with setup, configuration, commands and outputs.
2. Architecture document.
3. Entity schema and relationship documents.
4. Complete feature dictionary.
5. Fraud-scenario documentation.
6. Generation and reproducibility guide.
7. Leakage assessment.
8. Actual dataset summary and quality reports.

## 17. Tests

Automate tests for small-scale generation, seed reproducibility, key integrity, tenant isolation, financial arithmetic, all 15 scenarios, labels/cases, same-timestamp exclusion, future-event exclusion, chronological and company-held-out splits, training-only preprocessing, export round-trip and feature alignment.

Include a small end-to-end smoke test.

## 18. Performance and quality

Use maintainable, typed, modular Python. Prefer vectorized/grouped processing over row-wise loops. Use Pandas or Polars where appropriate, PyArrow/Parquet, chunked generation and restartable stages where practical. Log stage duration, row counts and memory observations. Do not create placeholder modules for required features.

## 19. Required implementation sequence

1. Inspect project context and read this specification.
2. Create schemas, architecture and YAML configuration.
3. Implement entities and legitimate financial activity.
4. Implement all 15 fraud scenarios and labels.
5. Build raw relational and unified event datasets.
6. Build four domain-specific datasets.
7. Engineer causal historical/behavioural features.
8. Create chronological and company-held-out splits.
9. Implement quality and leakage validation.
10. Export Parquet and optional CSV.
11. Complete documentation and reports.
12. Run unit/integration tests.
13. Run a small end-to-end generation and fix failures.
14. Run full default generation if resources permit.
15. If full generation is blocked by resources, provide exact reproducible commands and state what was not run.

Do not stop after planning or scaffolding. Implement the complete pipeline.

## 20. Acceptance criteria and final report

Complete only when all entities/relationships and tenant checks work; all 15 scenarios are implemented/documented/tested; labels are consistent and excluded from predictors; raw, unified and four domain datasets are generated; causal features and splits are validated; Parquet exports, metadata, quality/leakage reports, documentation and tests are complete; and a small end-to-end run succeeds.

At completion report:
- Files created.
- Generator version/configuration.
- Row counts by entity and modelling dataset.
- Fraud cases, affected records, labelled events, prevalence and scenario distribution.
- Split sizes and time boundaries.
- Company-held-out details.
- Feature counts and categorical columns.
- Data quality and leakage results.
- Test results.
- Runtime/memory observations.
- Unresolved limitations.

Never fabricate metrics or claim unexecuted tests/generation passed.

## 21. Definition of success

A self-contained `custom-dataset/` project can reproducibly generate a synthetic corporate-spending environment, inject coherent fraud patterns, create ground-truth labels, engineer leakage-safe features, produce evaluation splits and export TransactIQ-ready modelling datasets. The data must be described as synthetic research data, not real customer data or proof of real-world performance.
