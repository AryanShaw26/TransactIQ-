"""Repair four raw Parquet exports from their unchanged CSV source files."""
from __future__ import annotations

import csv
import gc
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.parquet as pq

from audit_parquet_integrity import audit_file_pair

ROOT = Path(__file__).resolve().parent
TABLES = ("card_transactions", "expense_claims", "vendor_invoices", "payments")


def infer_sparse_type(csv_path: Path, column: str) -> pa.DataType:
    seen = 0
    all_int = True
    all_float = True
    all_bool = True
    with csv_path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            value = row[column]
            if value == "":
                continue
            seen += 1
            all_bool &= value.lower() in ("true", "false")
            try:
                int(value)
            except ValueError:
                all_int = False
            try:
                float(value)
            except ValueError:
                all_float = False
    if not seen:
        return pa.null()
    if all_bool:
        return pa.bool_()
    if all_int:
        return pa.int64()
    if all_float:
        return pa.float64()
    return pa.string()


def repair_table(name: str, backup_dir: Path, manifest: dict) -> dict:
    csv_path = ROOT / "data/raw" / f"{name}.csv"
    parquet_path = ROOT / "data/raw" / f"{name}.parquet"
    backup_path = backup_dir / f"{name}.parquet.original"
    if not backup_path.exists():
        shutil.copy2(parquet_path, backup_path)

    old_schema = pq.ParquetFile(parquet_path).schema_arrow
    with csv_path.open(encoding="utf-8", newline="") as stream:
        columns = next(csv.reader(stream))
    old_types = {field.name: field.type for field in old_schema}
    types = {column: (old_types[column] if column in old_types else infer_sparse_type(csv_path, column)) for column in columns}
    read_options = pacsv.ReadOptions(autogenerate_column_names=False, use_threads=True)
    convert_options = pacsv.ConvertOptions(column_types=types, strings_can_be_null=True, null_values=[""])
    table = pacsv.read_csv(csv_path, read_options=read_options, convert_options=convert_options)
    temp_path = parquet_path.with_name(f"{name}.repair-tmp.parquet")
    temp_path.unlink(missing_ok=True)
    pq.write_table(table, temp_path, compression="zstd")

    entry = next(item for item in manifest["files"] if item["format"] == "parquet" and Path(item["path"]).stem == name and "data\\raw" in item["path"])
    check = audit_file_pair(temp_path, entry["rows"], csv_path)
    if not check["row_count_ok"] or not check["content_equal"] or check["columns"] != columns:
        temp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Repair validation failed before replacement for {name}: {check}")
    # Re-read the temporary physical Parquet before replacing the original.
    physical = pq.read_table(temp_path)
    if physical.num_rows != entry["rows"] or physical.schema.names != columns:
        del physical
        gc.collect()
        temp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Physical readback failed before replacement for {name}")
    del physical
    gc.collect()
    temp_path.replace(parquet_path)
    final_check = audit_file_pair(parquet_path, entry["rows"])
    if not final_check["row_count_ok"] or not final_check["content_equal"]:
        shutil.copy2(backup_path, parquet_path)
        raise RuntimeError(f"Post-replacement validation failed for {name}; original restored")
    return {"csv": str(csv_path.relative_to(ROOT)), "parquet": str(parquet_path.relative_to(ROOT)),
            "backup": str(backup_path.relative_to(ROOT)), "rows": final_check["rows"],
            "columns": final_check["columns"], "types": final_check["types"],
            "null_counts": final_check["null_counts"], "csv_parquet_equal": final_check["content_equal"],
            "csv_to_parquet_type_policy": "Existing columns preserve original Parquet physical types; sparse columns infer bool/int64/float64/string from all non-null CSV values; empty CSV cells become Parquet nulls."}


def main() -> None:
    manifest_path = ROOT / "reports/generated/manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    backup_dir = ROOT / "reports/generated/parquet_repair_backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    results = {name: repair_table(name, backup_dir, manifest) for name in TABLES}
    status = {"repair_version": "1.2.1", "completed_at_utc": datetime.now(timezone.utc).isoformat(),
              "source_of_truth": "existing CSV files; CSV files not modified", "repaired_tables": results,
              "backup_policy": "Original Parquet files retained as .original backups until complete 73-file audit passes."}
    out = ROOT / "reports/generated/parquet_repair_status.json"
    out.write_text(json.dumps(status, indent=2), encoding="utf-8")
    print(json.dumps({"repaired": list(results), "all_readback_equal": all(x["csv_parquet_equal"] for x in results.values())}, indent=2))


if __name__ == "__main__":
    main()
