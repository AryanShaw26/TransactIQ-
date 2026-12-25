"""Read and validate every Parquet artifact listed by the generated manifest."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "reports/generated/manifest.json"
META = {"event_id", "company_id", "event_type", "event_timestamp"}
FORBIDDEN = ("is_fraud", "fraud", "label", "scenario", "case_id", "investigation")


def _value_equal(csv_value: str, parquet_value: Any, field: pa.Field) -> bool:
    if parquet_value is None:
        return csv_value == ""
    if pa.types.is_integer(field.type):
        return int(csv_value) == parquet_value
    if pa.types.is_floating(field.type):
        return math.isfinite(parquet_value) and float(csv_value) == parquet_value
    if pa.types.is_boolean(field.type):
        return csv_value.lower() == str(parquet_value).lower()
    return csv_value == str(parquet_value)


def audit_file_pair(parquet_path: Path, manifest_rows: int | None = None, csv_path: Path | None = None) -> dict[str, Any]:
    """Read a complete Parquet file and compare every value to its CSV twin."""
    csv_path = csv_path or parquet_path.with_suffix(".csv")
    parquet_file = pq.ParquetFile(parquet_path)
    schema = parquet_file.schema_arrow
    physical_rows = parquet_file.metadata.num_rows
    row_count_ok = manifest_rows is None or physical_rows == manifest_rows
    if not csv_path.is_file():
        try:
            display_path = str(parquet_path.relative_to(ROOT))
        except ValueError:
            display_path = str(parquet_path)
        return {"path": display_path, "rows": physical_rows,
                "row_count_ok": row_count_ok, "csv_exists": False, "content_equal": False,
                "schema": str(schema), "null_counts": {}, "infinite_values": 0}
    content_equal = True
    csv_rows = 0
    null_counts = {field.name: 0 for field in schema}
    infinite_values = 0
    with csv_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        csv_header = reader.fieldnames or []
        if csv_header != schema.names:
            content_equal = False
        csv_iter = iter(reader)
        for batch in parquet_file.iter_batches(batch_size=8192):
            records = batch.to_pylist()
            for record in records:
                try:
                    csv_record = next(csv_iter)
                except StopIteration:
                    content_equal = False
                    break
                csv_rows += 1
                for field in schema:
                    value = record[field.name]
                    if value is None:
                        null_counts[field.name] += 1
                    elif pa.types.is_floating(field.type) and not math.isfinite(value):
                        infinite_values += 1
                    if not _value_equal(csv_record.get(field.name, ""), value, field):
                        content_equal = False
        if next(csv_iter, None) is not None:
            content_equal = False
    try:
        display_path = str(parquet_path.relative_to(ROOT))
    except ValueError:
        display_path = str(parquet_path)
    parquet_file.close()
    return {"path": display_path, "rows": physical_rows,
            "csv_rows": csv_rows, "row_count_ok": row_count_ok and csv_rows == physical_rows,
            "csv_exists": True, "content_equal": content_equal, "schema": str(schema),
            "columns": schema.names, "types": {field.name: str(field.type) for field in schema},
            "null_counts": {key: count for key, count in null_counts.items() if count},
            "infinite_values": infinite_values}


def audit() -> dict[str, Any]:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    parquet_entries = [entry for entry in manifest["files"] if entry.get("format") == "parquet"]
    file_results = {}
    for entry in parquet_entries:
        path = ROOT / Path(entry["path"])
        file_results[entry["path"]] = audit_file_pair(path, entry.get("rows"))

    checks = []
    def add(name: str, passed: bool, detail: Any):
        checks.append({"name": name, "status": "PASS" if passed else "FAIL", "detail": detail})

    all_read = all(result.get("csv_exists") for result in file_results.values())
    add("all_manifest_parquet_files_read", all_read, {"files": len(file_results), "readable": sum(x.get("csv_exists", False) for x in file_results.values())})
    add("parquet_row_counts_match_manifest", all(x.get("row_count_ok", False) for x in file_results.values()),
        {"files_checked": len(file_results), "mismatches": [p for p, x in file_results.items() if not x.get("row_count_ok")]})
    add("csv_parquet_order_and_content_match", all(x.get("content_equal", False) for x in file_results.values()),
        {"files_checked": len(file_results), "mismatches": [p for p, x in file_results.items() if not x.get("content_equal")]})
    add("no_infinite_values", all(x.get("infinite_values", 0) == 0 for x in file_results.values()),
        {"infinite_values": sum(x.get("infinite_values", 0) for x in file_results.values())})

    domain_info = {}
    for domain, spec in manifest["features"].items():
        key = domain.lower()
        master_path = f"data\\features\\{key}_features.parquet"
        master = file_results[master_path]
        columns = master.get("columns", [])
        master_schema = pq.ParquetFile(ROOT / Path(master_path)).schema_arrow
        field_types = {field.name: field.type for field in master_schema}
        expected_columns = ["event_id", "company_id", "event_type", "event_timestamp"] + spec["features"]
        schema_order_ok = columns == expected_columns
        numeric = set(spec["numeric_columns"])
        categorical = set(spec["categorical_columns"])
        type_ok = (numeric | categorical) == set(spec["features"]) and not numeric & categorical
        type_ok = type_ok and all(c in field_types and (pa.types.is_integer(field_types[c]) or pa.types.is_floating(field_types[c])) for c in numeric)
        type_ok = type_ok and all(c in field_types and pa.types.is_string(field_types[c]) for c in categorical)
        required_missing = {c: master.get("null_counts", {}).get(c, 0) for c in ("event_id", "company_id", "event_type", "event_timestamp", *categorical)}
        no_unexpected_missing = all(count == 0 for count in required_missing.values())
        no_all_null_columns = all(count < master.get("rows", 0) for count in master.get("null_counts", {}).values())
        predictors = set(spec["features"])
        forbidden = [c for c in predictors if any(token in c.lower() for token in FORBIDDEN)]
        add(f"{key}_physical_feature_schema", schema_order_ok, {"columns": len(columns), "order_matches_manifest": schema_order_ok})
        add(f"{key}_physical_feature_types", type_ok, {"numeric": len(numeric), "categorical": sorted(categorical), "types_match_contract": type_ok})
        add(f"{key}_feature_missing_values", no_unexpected_missing and no_all_null_columns,
            {"required_metadata_and_categoricals_null_counts": required_missing,
             "all_null_columns": [c for c, count in master.get("null_counts", {}).items() if count >= master.get("rows", 0)]})
        add(f"{key}_no_forbidden_predictors", not forbidden, {"forbidden_columns": forbidden})

        # Split schemas must exactly equal the physical master schema.
        for split in ("train", "validation", "test"):
            part_path = f"data\\splits\\{key}\\{split}_features.parquet"
            add(f"{key}_{split}_feature_order", file_results[part_path].get("columns") == columns,
                {"matches_master": file_results[part_path].get("columns") == columns})
            target_path = f"data\\splits\\{key}\\{split}_targets.parquet"
            target_columns = file_results[target_path].get("columns", [])
            add(f"{key}_{split}_target_schema", target_columns == ["event_id", "is_fraud"], {"columns": target_columns})
            feature_ids = [r["event_id"] for r in pq.read_table(ROOT / Path(part_path), columns=["event_id"]).to_pylist()]
            target_ids = [r["event_id"] for r in pq.read_table(ROOT / Path(target_path), columns=["event_id"]).to_pylist()]
            add(f"{key}_{split}_feature_target_alignment", feature_ids == target_ids,
                {"rows": len(feature_ids), "aligned": feature_ids == target_ids})

        matrix_columns = ["event_id"] + spec["numeric_columns"]
        for split in ("train_normal", "validation", "test"):
            matrix_path = f"data\\splits\\{key}\\isolation_forest_{split}_numeric.parquet"
            add(f"{key}_{split}_isolation_forest_columns", file_results[matrix_path].get("columns") == matrix_columns,
                {"columns_match_numeric_contract": file_results[matrix_path].get("columns") == matrix_columns,
                 "numeric_features": len(numeric)})
        train_path = ROOT / Path(f"data\\splits\\{key}\\train_targets.parquet")
        normal_path = ROOT / Path(f"data\\splits\\{key}\\isolation_forest_train_normal_numeric.parquet")
        targets = {r["event_id"]: r["is_fraud"] for r in pq.read_table(train_path).to_pylist()}
        normal_ids = [r["event_id"] for r in pq.read_table(normal_path, columns=["event_id"]).to_pylist()]
        normal_only = all(targets.get(event_id) == 0 for event_id in normal_ids)
        add(f"{key}_isolation_forest_normal_training_rows", normal_only,
            {"rows": len(normal_ids), "all_legitimate": normal_only})

        for split in ("train", "test"):
            feature_path = f"data\\splits\\company_holdout\\{key}\\{split}_features.parquet"
            target_path = f"data\\splits\\company_holdout\\{key}\\{split}_targets.parquet"
            feature_columns = file_results[feature_path].get("columns", [])
            ids_feature = [x["event_id"] for x in pq.read_table(ROOT / Path(feature_path), columns=["event_id"]).to_pylist()]
            ids_target = [x["event_id"] for x in pq.read_table(ROOT / Path(target_path), columns=["event_id"]).to_pylist()]
            aligned = ids_feature == ids_target
            add(f"{key}_company_holdout_{split}_schema_alignment", feature_columns == columns and aligned,
                {"feature_schema_matches": feature_columns == columns, "feature_target_aligned": aligned})
        domain_info[domain] = {"features": len(spec["features"]), "numeric": len(numeric), "categorical": len(categorical)}

    fail = sum(check["status"] == "FAIL" for check in checks)
    return {"audit_version": "1.2-parquet-final", "parquet_reader": f"pyarrow {pa.__version__}",
            "parquet_files_read": len(file_results), "checks": checks, "files": file_results,
            "domains": domain_info, "summary": {"pass": len(checks) - fail, "fail": fail}}


if __name__ == "__main__":
    result = audit()
    out_json = ROOT / "reports/generated/parquet_integrity_audit.json"
    out_json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    lines = ["# TransactIQ Custom Dataset V1.2 Final Parquet Integrity Audit", "",
             f"Reader: PyArrow {pa.__version__}. Read and audited **{result['parquet_files_read']} Parquet files**.", "",
             f"Result: **{result['summary']['pass']} PASS, {result['summary']['fail']} FAIL**.", "",
             "Every Parquet file listed in the manifest was read, counted, schema inspected, checked against its CSV twin, and scanned for infinite values.", "",
             "## Checks", "", "| Check | Status | Evidence |", "|---|---|---|"]
    lines.extend(f"| `{x['name']}` | **{x['status']}** | `{json.dumps(x['detail'], sort_keys=True)}` |" for x in result["checks"])
    lines += ["", "## Domain feature contracts", "", "| Domain | Features | Numeric | Categorical |", "|---|---:|---:|---:|"]
    lines.extend(f"| {domain} | {data['features']} | {data['numeric']} | {data['categorical']} |" for domain, data in result["domains"].items())
    (ROOT / "reports/generated/parquet_integrity_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest_path = MANIFEST_PATH
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["parquet_integrity_audit"] = {"report": "reports/generated/parquet_integrity_audit.md",
                                           "details": "reports/generated/parquet_integrity_audit.json",
                                           "pyarrow_version": pa.__version__, "summary": result["summary"],
                                           "parquet_files_read": result["parquet_files_read"]}
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    if result["summary"]["fail"]:
        raise SystemExit(1)
